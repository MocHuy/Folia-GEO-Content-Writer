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
from ..n5_repository import N5Repository
from ..source_repository import SourceRepository
from ..api.errors import ApiError


class Store:
    managed_schema = False

    def __init__(self, path, initial_state=None):
        requested = Path(path)
        self.path = requested if requested.suffix in (".db", ".sqlite", ".sqlite3") else requested.with_suffix(".sqlite3")
        self.legacy_path = requested if requested.suffix == ".json" else self.path.with_suffix(".json")
        self.lock = threading.RLock()
        self.live_activity = {}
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
        self._initialize(self.legacy_path, initial_state)

    def _initialize(self, legacy_path=None, initial_state=None):
        with self.connect() as db:
            present = db.execute("SELECT 1 FROM workspace_meta WHERE key='schemaVersion'").fetchone()
        self.n5 = N5Repository(self)
        self.source_repo = SourceRepository(self)
        with self.connect() as db:
            self.generation = db.execute("SELECT value FROM n5_meta WHERE key='generation'").fetchone()[0]
        if present:
            self.state = self._load()
            # Additive backfill: existing articles/users/sessions are never reset.
            with self.connect() as db:
                for article in self.state['articles']:
                    self.n5.capture(db, article, self.state['brand'])
                for source in self.state['sources']:
                    self.source_repo.backfill_source(db, source)
        else:
            existing = legacy_path is not None and legacy_path.exists()
            state = json.loads(legacy_path.read_text(encoding="utf-8-sig")) if existing else copy.deepcopy(initial_state if initial_state is not None else TEMPLATE)
            if state.get("schemaVersion") not in (1, 2, 3):
                raise ValueError("Workspace không hợp lệ; giữ file để kiểm tra.")
            if existing and state["schemaVersion"] != 3:
                backup = legacy_path.with_suffix(legacy_path.suffix + ".before-python.bak")
                if not backup.exists():
                    shutil.copyfile(legacy_path, backup)
            # The original JSON file remains untouched as a migration backup.
            self.state = migrate_workspace(state, existing)
            with self.connect() as db:
                for source in self.state['sources']:
                    self.source_repo.backfill_source(db, source)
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
            db.execute('BEGIN')
            self.generation = db.execute("SELECT value FROM n5_meta WHERE key='generation'").fetchone()[0]
            state = {key: json.loads(value) for key, value in db.execute("SELECT key, value FROM workspace_meta")}
            state["articles"] = [json.loads(row[0]) for row in db.execute("SELECT data FROM articles ORDER BY position")]
            state["sources"] = [json.loads(row[0]) for row in db.execute("SELECT data FROM sources ORDER BY position")]
        if state.get("schemaVersion") != 3:
            raise ValueError("Workspace không tương thích.")
        return state

    def save(self):
        with self.atomic_change():
            pass

    @contextmanager
    def atomic_change(self):
        """Workspace, profile pointers and audit commit together; restore RAM on rollback.

        Callers may only do local DB work while inside this context.
        """
        with self.lock:
            original = copy.deepcopy(self.state)
            generation = self.generation
            try:
                with self.connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    current = db.execute("SELECT value FROM n5_meta WHERE key='generation'").fetchone()[0]
                    if current != generation:
                        raise ApiError(409, 'Workspace đã được tiến trình khác thay đổi. Khởi động lại backend để tải dữ liệu mới.')
                    yield db
                    self._write_state(db)
                self.generation = generation + 1
            except BaseException:
                self.state.clear()
                self.state.update(original)
                self.generation = generation
                raise

    def _write_state(self, db):
        for key, value in self.state.items():
            if key not in ("articles", "sources"):
                db.execute("INSERT INTO workspace_meta VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value=excluded.value", (key, json.dumps(value, ensure_ascii=False)))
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
        for article in self.state['articles']:
            self.n5.capture(db, article, self.state['brand'])
            for historical in article.get('versions', []):
                if historical.get('content') and historical.get('contentVersion') is not None:
                    self.n5.capture(db, {**historical, 'id': article['id'], 'legacyImported': True,
                                         'legacyContentHash': historical.get('contentHash')}, {})
        for source in self.state['sources']:
            self.source_repo.sync_source_snapshot(db, source)
        db.execute("UPDATE n5_meta SET value=value+1 WHERE key='generation'")
