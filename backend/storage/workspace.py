"""SQLite workspace with one-time import from the previous JSON store."""

import copy
import json
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from ..demo import TEMPLATE
from .migration import migrate_workspace


class Store:
    def __init__(self, path):
        requested = Path(path)
        self.path = requested if requested.suffix in (".db", ".sqlite", ".sqlite3") else requested.with_suffix(".sqlite3")
        self.legacy_path = requested if requested.suffix == ".json" else self.path.with_suffix(".json")
        self.lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS workspace_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS articles (id TEXT PRIMARY KEY, position INTEGER NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sources (id TEXT PRIMARY KEY, position INTEGER NOT NULL, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, salt BLOB NOT NULL, password_hash BLOB NOT NULL, role TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS sessions (token_hash BLOB PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username), expires_at INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires_at);
            """)
            present = db.execute("SELECT 1 FROM workspace_meta WHERE key='schemaVersion'").fetchone()
        if present:
            self.state = self._load()
        else:
            existing = self.legacy_path.exists()
            state = json.loads(self.legacy_path.read_text(encoding="utf-8-sig")) if existing else copy.deepcopy(TEMPLATE)
            if state.get("schemaVersion") not in (1, 2, 3):
                raise ValueError("Workspace không hợp lệ; giữ file để kiểm tra.")
            if existing and state["schemaVersion"] != 3:
                backup = self.legacy_path.with_suffix(self.legacy_path.suffix + ".before-python.bak")
                if not backup.exists():
                    shutil.copyfile(self.legacy_path, backup)
            # The original JSON file remains untouched as a migration backup.
            self.state = migrate_workspace(state, existing)
            self.save()

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA busy_timeout=10000")
            with db:
                yield db
        finally:
            db.close()

    def _load(self):
        with self.connect() as db:
            state = {key: json.loads(value) for key, value in db.execute("SELECT key, value FROM workspace_meta")}
            state["articles"] = [json.loads(row[0]) for row in db.execute("SELECT data FROM articles ORDER BY position")]
            state["sources"] = [json.loads(row[0]) for row in db.execute("SELECT data FROM sources ORDER BY position")]
        if state.get("schemaVersion") != 3:
            raise ValueError("SQLite workspace không tương thích.")
        return state

    def save(self):
        with self.lock, self.connect() as db:
            for key, value in self.state.items():
                if key not in ("articles", "sources"):
                    db.execute("INSERT OR REPLACE INTO workspace_meta VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False)))
            db.execute("DELETE FROM articles")
            db.executemany("INSERT INTO articles VALUES (?, ?, ?)", (
                (item["id"], index, json.dumps(item, ensure_ascii=False))
                for index, item in enumerate(self.state["articles"])
            ))
            db.execute("DELETE FROM sources")
            db.executemany("INSERT INTO sources VALUES (?, ?, ?)", (
                (item["id"], index, json.dumps(item, ensure_ascii=False))
                for index, item in enumerate(self.state["sources"])
            ))
