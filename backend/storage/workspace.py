"""SQLite workspace with one-time import from the previous JSON store."""

import copy
import json
import shutil
import sqlite3
import threading
import hashlib
from contextlib import contextmanager
from pathlib import Path

from backend.core.fixtures import TEMPLATE
from backend.domains.knowledge.newsroom_corpus import remove_legacy_mislabeled_web_sources
from .migration import migrate_workspace
from backend.storage.publication_repository import N5Repository
from backend.domains.knowledge.source_repository import SourceRepository
from ..api.errors import ApiError


class Store:
    managed_schema = False
    closed = False

    def require_open(self):
        if self.closed:
            raise ApiError(404, "Không tìm thấy tòa soạn.")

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
            # Older workspaces contained four authored fixtures mislabeled as
            # live web sources. Remove them from the library on reopen so the
            # authoring UI does not offer them for new research.
            if remove_legacy_mislabeled_web_sources(self.state):
                self.save()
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
            remove_legacy_mislabeled_web_sources(self.state)
            with self.connect() as db:
                for source in self.state['sources']:
                    self.source_repo.backfill_source(db, source)
            self.save()

    @contextmanager
    def connect(self):
        self.require_open()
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
        state = self.source_repo.unpack(state)
        self._saved_fingerprints = self._fingerprints(state)
        return state

    @staticmethod
    def _fingerprints(state):
        def fingerprint(value):
            return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return {key: ({item['id']: (index, fingerprint(item)) for index, item in enumerate(value)}
                      if key in ('articles', 'sources') else fingerprint(value)) for key, value in state.items()}

    def save(self):
        with self.atomic_change():
            pass

    def update_source_metadata(self, source, changes):
        """Persist a source metadata edit without rewriting articles or verifying every blob."""
        with self.lock:
            with self.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                current = db.execute("SELECT value FROM n5_meta WHERE key='generation'").fetchone()[0]
                if current != self.generation:
                    raise ApiError(409, 'Workspace đã thay đổi. Tải lại trước khi thử lại.')
                row = db.execute('SELECT data FROM sources WHERE id=?', (source['id'],)).fetchone()
                if not row:
                    raise ApiError(404, 'Không tìm thấy nguồn.')
                packed = json.loads(row[0])
                target = packed['metadata'] if '_sourceRef' in packed else packed
                target.update(copy.deepcopy(changes))
                db.execute('UPDATE sources SET data=? WHERE id=?', (json.dumps(packed, ensure_ascii=False), source['id']))
                db.execute("UPDATE n5_meta SET value=value+1 WHERE key='generation'")
            source.update(copy.deepcopy(changes))
            self.generation += 1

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
                self._saved_fingerprints = self._fingerprints(self.state)
            except BaseException:
                self.state.clear()
                self.state.update(original)
                self.generation = generation
                raise

    def _write_state(self, db):
        from ..domains.knowledge.article_sources import sync_usage
        old = getattr(self, '_saved_fingerprints', {})
        before = self._fingerprints(self.state)
        changed = {key: [item for item in self.state[key]
                         if before[key][item['id']] != old.get(key, {}).get(item['id'])]
                   for key in ('articles', 'sources')}
        for article in changed['articles']:
            sync_usage(article)
        for source in changed['sources']:
            self.source_repo.sync_source_snapshot(db, source)
        snapshots = {}
        for key, value in self.state.items():
            if key not in ("articles", "sources"):
                if old.get(key) != before[key]:
                    db.execute("INSERT INTO workspace_meta VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value=excluded.value", (key, json.dumps(self.source_repo.pack(value, db, snapshots), ensure_ascii=False)))
        for table in ('articles', 'sources'):
            ids = set(before[table])
            # On bootstrap there may be legacy rows absent from the in-memory state.
            previous = set(old.get(table, {})) if table in old else {row[0] for row in db.execute(f'SELECT id FROM {table}')}
            for removed in previous - ids:
                db.execute(f'DELETE FROM {table} WHERE id=?', (removed,))
            for item in changed[table]:
                packed = self.source_repo.pack(item, db, snapshots)
                db.execute(f'INSERT INTO {table} (id, position, data) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET position=excluded.position, data=excluded.data',
                           (item['id'], before[table][item['id']][0], json.dumps(packed, ensure_ascii=False)))
        for removed in set(old) - set(before):
            if removed not in ('articles', 'sources'):
                db.execute('DELETE FROM workspace_meta WHERE key=?', (removed,))
        captures = self.state['articles'] if old.get('brand') != before.get('brand') else changed['articles']
        for article in captures:
            self.n5.capture(db, article, self.state['brand'])
            for historical in article.get('versions', []):
                if historical.get('content') and historical.get('contentVersion') is not None:
                    self.n5.capture(db, {**historical, 'id': article['id'], 'legacyImported': True,
                                         'legacyContentHash': historical.get('contentHash')}, {})
        db.execute("UPDATE n5_meta SET value=value+1 WHERE key='generation'")
