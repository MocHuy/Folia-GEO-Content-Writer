"""SQLite workspace with one-time import from the previous JSON store."""

import copy
import json
import shutil
import sqlite3
import threading
import hashlib
import time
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

    def sync_if_stale(self, *, force: bool = False) -> bool:
        """Reload in-memory state if another process (e.g. standalone AI worker) advanced generation."""
        now_ts = time.monotonic()
        with self.lock:
            if not force and (now_ts - getattr(self, "_last_sync_check", 0.0)) < 0.25:
                return False
            self._last_sync_check = now_ts
            with self.connect() as db:
                row = db.execute("SELECT value FROM n5_meta WHERE key='generation'").fetchone()
            if not row or row[0] == self.generation:
                return False
            fresh = self._load()
            self.state.clear()
            self.state.update(fresh)
            return True

    def _merge_concurrent_db_state(self, db, base_fp):
        """Merge strictly non-conflicting local diff (base_fp -> self.state) onto latest DB state.

        Raises ApiError(409) when the caller has no local diff (stale blind save) or when
        both processes modified the same top-level key or the same article/source ID.
        """
        latest = {key: json.loads(value) for key, value in db.execute("SELECT key, value FROM workspace_meta")}
        latest["articles"] = [json.loads(row[0]) for row in db.execute("SELECT data FROM articles ORDER BY position")]
        latest["sources"] = [json.loads(row[0]) for row in db.execute("SELECT data FROM sources ORDER BY position")]
        latest = self.source_repo.unpack(latest)
        latest_fp = self._fingerprints(latest)
        local_fp = self._fingerprints(self.state)

        local_meta_changed = {
            k for k in (set(local_fp) | set(base_fp)) - {"articles", "sources"}
            if local_fp.get(k) != base_fp.get(k)
        }
        remote_meta_changed = {
            k for k in (set(latest_fp) | set(base_fp)) - {"articles", "sources"}
            if latest_fp.get(k) != base_fp.get(k)
        }
        if local_meta_changed & remote_meta_changed:
            raise ApiError(409, "Workspace đã thay đổi từ tiến trình khác.")

        local_table_changed = {}
        for table in ("articles", "sources"):
            base_map = base_fp.get(table, {})
            local_map = local_fp.get(table, {})
            latest_map = latest_fp.get(table, {})
            l_changed = {
                i for i in set(base_map) | set(local_map)
                if (local_map.get(i) or (None, None))[1] != (base_map.get(i) or (None, None))[1]
            }
            r_changed = {
                i for i in set(base_map) | set(latest_map)
                if (latest_map.get(i) or (None, None))[1] != (base_map.get(i) or (None, None))[1]
            }
            if l_changed & r_changed:
                raise ApiError(409, "Workspace đã thay đổi từ tiến trình khác.")
            local_table_changed[table] = l_changed

        if not local_meta_changed and not any(local_table_changed.values()):
            raise ApiError(409, "Workspace đã thay đổi từ tiến trình khác.")

        merged = copy.deepcopy(latest)
        for key in local_meta_changed:
            if key in self.state:
                merged[key] = copy.deepcopy(self.state[key])
            else:
                merged.pop(key, None)

        for table in ("articles", "sources"):
            base_map = base_fp.get(table, {})
            local_map = local_fp.get(table, {})
            local_items = {item["id"]: item for item in self.state.get(table, [])}
            latest_items = list(merged.get(table, []))
            latest_by_id = {item["id"]: idx for idx, item in enumerate(latest_items)}
            # Apply removals made locally since last save/load
            removed_ids = set(base_map) - set(local_map)
            if removed_ids:
                latest_items = [item for item in latest_items if item["id"] not in removed_ids]
                latest_by_id = {item["id"]: idx for idx, item in enumerate(latest_items)}
            # Apply additions & edits made locally since last save/load
            for item_id in local_table_changed[table]:
                if item_id in local_items:
                    updated_item = copy.deepcopy(local_items[item_id])
                    if item_id in latest_by_id:
                        latest_items[latest_by_id[item_id]] = updated_item
                    else:
                        latest_items.append(updated_item)
                        latest_by_id[item_id] = len(latest_items) - 1
            merged[table] = latest_items

        self.state.clear()
        self.state.update(merged)
        self._saved_fingerprints = latest_fp

    def update_source_metadata(self, source, changes):
        """Persist a source metadata edit without rewriting articles or verifying every blob."""
        with self.lock:
            with self.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                current = db.execute("SELECT value FROM n5_meta WHERE key='generation'").fetchone()[0]
                row = db.execute('SELECT data FROM sources WHERE id=?', (source['id'],)).fetchone()
                if not row:
                    raise ApiError(404, 'Không tìm thấy nguồn.')
                packed = json.loads(row[0])
                target = packed['metadata'] if '_sourceRef' in packed else packed
                target.update(copy.deepcopy(changes))
                db.execute('UPDATE sources SET data=? WHERE id=?', (json.dumps(packed, ensure_ascii=False), source['id']))
                db.execute("UPDATE n5_meta SET value=value+1 WHERE key='generation'")
            source.update(copy.deepcopy(changes))
            self.generation = current + 1

    @contextmanager
    def atomic_change(self):
        """Workspace, profile pointers and audit commit together; restore RAM on rollback.

        Supports concurrent multi-process writers by merging non-conflicting changes
        against the latest DB generation instead of failing with a single-process 409.
        """
        with self.lock:
            original = copy.deepcopy(self.state)
            generation = self.generation
            saved_fp_backup = copy.deepcopy(getattr(self, "_saved_fingerprints", {}))
            try:
                with self.connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    current = db.execute("SELECT value FROM n5_meta WHERE key='generation'").fetchone()[0]
                    yield db
                    if current != generation:
                        self._merge_concurrent_db_state(db, saved_fp_backup)
                    self._write_state(db)
                self.generation = current + 1
                self._saved_fingerprints = self._fingerprints(self.state)
            except BaseException:
                self.state.clear()
                self.state.update(original)
                self.generation = generation
                self._saved_fingerprints = saved_fp_backup
                raise

    def _write_state(self, db):
        from ..domains.knowledge.article_sources import sync_usage
        old = getattr(self, '_saved_fingerprints', {})
        before = self._fingerprints(self.state)
        changed = {}
        reordered = {}
        for key in ('articles', 'sources'):
            old_map = old.get(key, {})
            changed_items = []
            reordered_items = []
            for item in self.state[key]:
                new_pos, new_hash = before[key][item['id']]
                old_entry = old_map.get(item['id'])
                if old_entry is None or old_entry[1] != new_hash:
                    changed_items.append(item)
                elif old_entry[0] != new_pos:
                    reordered_items.append((new_pos, item['id']))
            changed[key] = changed_items
            reordered[key] = reordered_items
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
            # Position-only shifts (e.g. deleting or prepending an item) need only a lightweight position update,
            # avoiding repacking/re-hydrating snapshots and re-uploading unchanged JSON rows.
            for start in range(0, len(reordered[table]), 100):
                batch = reordered[table][start:start + 100]
                cases = " ".join("WHEN ? THEN ?" for _ in batch)
                placeholders = ",".join("?" for _ in batch)
                params = []
                batch_ids = []
                for pos, item_id in batch:
                    params.extend((item_id, pos))
                    batch_ids.append(item_id)
                db.execute(
                    f"UPDATE {table} SET position = CASE id {cases} END WHERE id IN ({placeholders})",
                    tuple(params + batch_ids),
                )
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
