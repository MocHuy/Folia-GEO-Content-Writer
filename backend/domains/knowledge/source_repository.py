"""Append-only snapshot repository and fetch log.

Manages immutable source_snapshots and append-only source_fetch_log tables,
database triggers, normalized content hashing, and domain crawl statistics.
"""

import copy
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.agent.content import now
from backend.domains.knowledge.source_retrieval import digest, snapshot as generate_snapshot_chunks
from backend.api.errors import ApiError

def default_trust_tier(domain):
    # Lazy import keeps the fetcher/repository dependency acyclic.
    from .domain_policy import load_policy
    return next((e['tier'] for e in load_policy() if e['domain'] == domain), 'C')



def normalized_content_hash(text: str) -> str:
    """NFC-normalized, whitespace-collapsed, trimmed SHA-256 content hash."""
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFC", text or "")).strip()
    return "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def compute_snapshot_id(source_id: str, original_url: Optional[str], content: str) -> str:
    """Canonical snapshot identity matching existing digest formula."""
    payload = {"id": source_id, "url": original_url, "content": content}
    return "sha256:" + digest(payload)


def save_raw_html(
    snapshot_id: str,
    raw_html_bytes: bytes,
    base_dir: str | Path = ".local/raw-snapshots",
) -> Dict[str, Any]:
    """Write raw HTML sidecar and return rawHtml metadata block."""
    folder = Path(base_dir)
    folder.mkdir(parents=True, exist_ok=True)
    # Raw bytes may change without changing the extracted text/snapshot identity.
    # Address sidecars by their own hash so refresh never overwrites old proof.
    clean_id = hashlib.sha256(raw_html_bytes).hexdigest()
    filename = f"sha256_{clean_id}.html"
    filepath = folder / filename
    filepath.write_bytes(raw_html_bytes)
    sha256_hash = "sha256:" + hashlib.sha256(raw_html_bytes).hexdigest()
    return {
        "sidecarPath": filepath.as_posix(),
        "byteSize": len(raw_html_bytes),
        "sha256": sha256_hash,
    }


def verify_raw_html(raw_html_meta: Optional[Dict[str, Any]]) -> bool:
    """Verify that the sidecar file exists and matches its recorded sha256."""
    if not raw_html_meta:
        return False
    path_str = raw_html_meta.get("sidecarPath") or raw_html_meta.get("path")
    if not path_str:
        return False
    path = Path(path_str)
    if not path.exists():
        return False
    try:
        data = path.read_bytes()
    except OSError:
        return False
    expected = raw_html_meta.get("sha256") or raw_html_meta.get("hash")
    actual = "sha256:" + hashlib.sha256(data).hexdigest()
    return expected == actual and len(data) == raw_html_meta.get('byteSize', len(data))


class SourceRepository:
    def __init__(self, store):
        self.store = store
        if getattr(store, "managed_schema", False):
            return
        with store.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS source_snapshots (
                    id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    captured_at TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS source_blobs (
                    id TEXT PRIMARY KEY, content TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS source_blobs_no_update BEFORE UPDATE ON source_blobs
                BEGIN SELECT RAISE(ABORT, 'immutable blob'); END;
                CREATE TRIGGER IF NOT EXISTS source_blobs_no_delete BEFORE DELETE ON source_blobs
                BEGIN SELECT RAISE(ABORT, 'immutable blob'); END;
                CREATE INDEX IF NOT EXISTS idx_source_snapshots_source ON source_snapshots(source_id, version);
                CREATE INDEX IF NOT EXISTS idx_source_snapshots_hash ON source_snapshots(content_hash);

                CREATE TRIGGER IF NOT EXISTS source_snapshots_no_update
                BEFORE UPDATE ON source_snapshots
                BEGIN
                    SELECT RAISE(ABORT, 'immutable snapshot');
                END;

                CREATE TRIGGER IF NOT EXISTS source_snapshots_no_delete
                BEFORE DELETE ON source_snapshots
                BEGIN
                    SELECT RAISE(ABORT, 'immutable snapshot');
                END;

                CREATE TABLE IF NOT EXISTS source_fetch_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fetch_call_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    at TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    data TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_source_fetch_log_call ON source_fetch_log(fetch_call_id);
                CREATE INDEX IF NOT EXISTS idx_source_fetch_log_domain ON source_fetch_log(domain);

                CREATE TRIGGER IF NOT EXISTS source_fetch_log_no_update
                BEFORE UPDATE ON source_fetch_log
                BEGIN
                    SELECT RAISE(ABORT, 'append-only fetch log');
                END;

                CREATE TRIGGER IF NOT EXISTS source_fetch_log_no_delete
                BEFORE DELETE ON source_fetch_log
                BEGIN
                    SELECT RAISE(ABORT, 'append-only fetch log');
                END;
            """)

    def register_snapshot(
        self,
        db,
        source: Dict[str, Any],
        raw_html_meta: Optional[Dict[str, Any]] = None,
        extraction_quality: Optional[Dict[str, Any]] = None,
        fetch_call_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Insert a new snapshot if changed, or reuse existing snapshot if unchanged."""
        source_id = source["id"]
        original_url = source.get("originalUrl")
        content = source.get("content", "")
        content_hash = normalized_content_hash(content)
        snapshot_id = compute_snapshot_id(source_id, original_url, content)
        if source.get('snapshotId') and source['snapshotId'] != snapshot_id:
            raise ValueError('Snapshot identity does not match content.')
        if source.get('contentHash') and source['contentHash'] != content_hash:
            raise ValueError('Content hash does not match content.')

        # 1. Exact match by snapshot_id (same source, url, and content)
        row = db.execute("SELECT data FROM source_snapshots WHERE id = ?", (snapshot_id,)).fetchone()
        if row:
            stored = self._hydrate(db, json.loads(row[0]))
            if stored['content'] != content:
                raise ValueError('Snapshot content mismatch.')
            return stored

        # 2. Check latest version for this source
        prev = db.execute(
            "SELECT version, content_hash, data FROM source_snapshots WHERE source_id = ? ORDER BY version DESC LIMIT 1",
            (source_id,),
        ).fetchone()

        if prev:
            prev_version, prev_content_hash, prev_data = prev
            # Whitespace-only changes do not increment version
            if prev_content_hash == content_hash:
                return self._hydrate(db, json.loads(prev_data))
            version = prev_version + 1
        else:
            version = 1

        # Derive chunks if not already attached
        chunks = source.get("chunks")
        if chunks is None:
            shared = db.execute('SELECT data FROM source_snapshots WHERE content_hash=? LIMIT 1', (content_hash,)).fetchone()
            template = self._hydrate(db, json.loads(shared[0])) if shared else None
            if template and template['content'] == content:
                chunks = [{**c, 'id': f'{snapshot_id}:c{i}', 'sourceId': source_id, 'snapshotId': snapshot_id,
                           'originalUrl': original_url, 'trustTier': source.get('trustTier'),
                           'metadata': {**c.get('metadata', {}), 'url': original_url, 'domain': source.get('domain'),
                                        'title': source.get('title'), 'trustTier': source.get('trustTier')}}
                          for i, c in enumerate(template['chunks'], 1)]
            else:
                chunks = generate_snapshot_chunks(source).get('chunks', [])
        else:
            generate_snapshot_chunks(source)  # Validate supplied offsets/identity, never regenerate them.

        trust_tier = source.get("trustTier")
        if 'trustTier' not in source and source.get("origin") == "web":
            domain = (source.get("domain") or "").lower().rstrip(".")
            trust_tier = default_trust_tier(domain)

        # Build complete snapshot record
        snapshot_record = {
            "snapshotId": snapshot_id,
            "sourceId": source_id,
            "newsroomId": source.get('newsroomId', getattr(self.store, 'newsroom_id', 'default')),
            "textScope": source.get('textScope', 'extracted-article' if source.get('origin') == 'web' else 'fixture'),
            "origin": source.get('origin', 'self-authored-fixture'),
            "version": version,
            "capturedAt": now(),
            "originalUrl": original_url,
            "requestedUrl": source.get("requestedUrl", original_url),
            "finalUrl": source.get("finalUrl", original_url),
            "domain": source.get("domain", "local"),
            "title": source.get("title", ""),
            "trustTier": trust_tier,
            "tierProvenance": source.get('tierProvenance'),
            "categories": source.get('categories', []),
            "content": content,
            "contentHash": content_hash,
            "chunkCount": len(chunks),
            "charCount": len(content),
            "chunks": chunks,
            "license": source.get("license"),
            "usageBasis": source.get("usageBasis"),
            "fetchedAt": source.get("fetchedAt"),
            "publishedAt": source.get("publishedAt"),
            "author": source.get("author"),
            "sourceUpdatedAt": source.get("sourceUpdatedAt"),
            "security": source.get("security", {"suspicious": False, "reasons": []}),
            "fetchCallId": fetch_call_id or source.get("fetchCallId"),
        }
        if raw_html_meta:
            snapshot_record["rawHtml"] = raw_html_meta
        elif source.get("rawHtml"):
            snapshot_record["rawHtml"] = source["rawHtml"]
        for key in ('publisher', 'publisherId', 'originalReportId', 'originalReportUrl'):
            if source.get(key):
                snapshot_record[key] = source[key]

        if extraction_quality:
            snapshot_record["extraction"] = extraction_quality
            snapshot_record["rawCounts"] = extraction_quality.get("rawCounts", {})
            snapshot_record["extractedCounts"] = extraction_quality.get("extractedCounts", {})
            snapshot_record["extractionWarnings"] = extraction_quality.get("warnings", [])
        elif source.get("extraction"):
            snapshot_record["extraction"] = source["extraction"]
            snapshot_record["rawCounts"] = source.get("rawCounts", {})
            snapshot_record["extractedCounts"] = source.get("extractedCounts", {})
            snapshot_record["extractionWarnings"] = source.get("extractionWarnings", [])

        blob_id = 'sha256:' + hashlib.sha256(content.encode('utf8')).hexdigest()
        snapshot_record['blobId'] = blob_id
        db.execute('INSERT INTO source_blobs (id, content) VALUES (?, ?) ON CONFLICT (id) DO NOTHING', (blob_id, content))
        persisted = {k: v for k, v in snapshot_record.items() if k != 'content'}
        db.execute(
            "INSERT INTO source_snapshots (id, source_id, version, captured_at, content_hash, data) VALUES (?, ?, ?, ?, ?, ?)",
            (
                snapshot_id,
                source_id,
                version,
                snapshot_record["capturedAt"],
                content_hash,
                json.dumps(persisted, ensure_ascii=False),
            ),
        )
        return snapshot_record

    def _hydrate(self, db, record):
        raw = record.get('rawHtml')
        if raw and not (self.store.verify_raw_html(raw, db=db) if raw.get('storage') == 'postgresql' else verify_raw_html(raw)):
            raise ValueError('Raw HTML sidecar hash mismatch or missing raw source proof.')
        if record.get('blobId'):
            row = db.execute('SELECT content FROM source_blobs WHERE id=?', (record['blobId'],)).fetchone()
            if not row or 'sha256:' + hashlib.sha256(row[0].encode('utf8')).hexdigest() != record['blobId']:
                raise ValueError('Missing or tampered source blob.')
            record['content'] = row[0]
        if (record['snapshotId'] != compute_snapshot_id(record['sourceId'], record.get('originalUrl'), record['content'])
                or record['contentHash'] != normalized_content_hash(record['content'])):
            raise ValueError('Tampered source snapshot.')
        generate_snapshot_chunks({**record, 'id': record['sourceId']})
        return record

    def get_snapshot(self, snapshot_id: str) -> Optional[Dict[str, Any]]:
        with self.store.connect() as db:
            row = db.execute("SELECT data FROM source_snapshots WHERE id = ?", (snapshot_id,)).fetchone()
            return self._hydrate(db, json.loads(row[0])) if row else None

    def list_snapshots(self, source_id: str) -> List[Dict[str, Any]]:
        with self.store.connect() as db:
            rows = db.execute(
                "SELECT data FROM source_snapshots WHERE source_id = ? ORDER BY version ASC",
                (source_id,),
            ).fetchall()
            return [self._hydrate(db, json.loads(row[0])) for row in rows]

    def evidence_ref(self, source):
        """Article-owned selection; full content remains in the newsroom repository."""
        snap = self.get_snapshot(source.get('snapshotId'))
        if not snap or snap['sourceId'] != source['id'] or snap['content'] != source.get('content'):
            raise ValueError('Missing or mismatched persisted evidence.')
        if source.get('contentHash') and source['contentHash'] != snap['contentHash']:
            raise ValueError('Evidence content hash does not match persisted source.')
        if any(source.get(k) != snap.get(k) for k in ('originalUrl', 'origin', 'domain', 'trustTier')):
            raise ValueError('Evidence provenance does not match persisted source.')
        generate_snapshot_chunks(source)
        bank = {c['id']: c for c in snap['chunks']}
        for chunk in source.get('chunks', []):
            stored = bank.get(chunk['id'])
            if not stored or any(chunk.get(k) != stored.get(k) for k in ('quote', 'sourceId', 'snapshotId', 'originalUrl', 'trustTier', 'security', 'start', 'end', 'startOffset', 'endOffset')):
                raise ValueError('Evidence chunk does not match stored source.')
        return {'sourceId': source['id'], 'snapshotId': snap['snapshotId'],
                'newsroomId': snap.get('newsroomId', 'default'), 'contentHash': snap['contentHash'],
                'chunkIds': [c['id'] for c in source.get('chunks', [])]}

    def resolve_evidence(self, ref, snapshots=None):
        snapshots = {} if snapshots is None else snapshots
        if ref['snapshotId'] not in snapshots:
            snapshots[ref['snapshotId']] = self.get_snapshot(ref['snapshotId'])
        snap = snapshots[ref['snapshotId']]
        if (not snap or snap['sourceId'] != ref['sourceId'] or snap['contentHash'] != ref['contentHash']
                or snap.get('newsroomId', 'default') != ref.get('newsroomId', 'default')):
            raise ValueError('Evidence reference does not resolve in this newsroom.')
        bank = {c['id']: c for c in snap['chunks']}
        if any(cid not in bank for cid in ref['chunkIds']):
            raise ValueError('Evidence chunk is missing.')
        return {**snap, 'id': snap['sourceId'], 'chunks': [bank[cid] for cid in ref['chunkIds']]}

    def pack(self, value, db, _snapshots=None):
        """Store source selections as immutable references in workspace JSON."""
        # This memo lives for one serialization only. A later transaction must
        # validate immutable blobs/sidecars again; it must never trust stale IO.
        _snapshots = {} if _snapshots is None else _snapshots
        if isinstance(value, list):
            return [self.pack(v, db, _snapshots) for v in value]
        if not isinstance(value, dict):
            return value
        if all(k in value for k in ('id', 'snapshotId', 'content', 'chunks')):
            selection_key = ('selection', hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest())
            if selection_key in _snapshots:
                return _snapshots[selection_key]
            sid = value['snapshotId']
            if sid not in _snapshots:
                row = db.execute('SELECT data FROM source_snapshots WHERE id=?', (sid,)).fetchone()
                _snapshots[sid] = self._hydrate(db, json.loads(row[0])) if row else None
            stored = _snapshots[sid]
            if stored:
                try:
                    generate_snapshot_chunks(value)
                except ValueError:
                    # Retain corrupt legacy input for audit; checker/approval reject it.
                    return value
                if stored['content'] != value['content'] or stored['sourceId'] != value['id']:
                    raise ValueError('Evidence does not match persisted snapshot.')
                packed = {'_sourceRef': {'snapshotId': value['snapshotId'], 'sourceId': value['id'],
                         'contentHash': stored['contentHash'], 'newsroomId': stored.get('newsroomId', 'default'),
                         'chunkIds': [c['id'] for c in value['chunks']]},
                        'metadata': {k: v for k, v in value.items() if k not in ('content', 'chunks', 'selectedText')},
                        'hasSelectedText': 'selectedText' in value,
                        'selection': [{k: v for k, v in c.items() if k != 'quote'} for c in value['chunks']]}
                _snapshots[selection_key] = packed
                return packed
        return {k: self.pack(v, db, _snapshots) for k, v in value.items()}

    def unpack(self, value, _snapshots=None):
        _snapshots = {} if _snapshots is None else _snapshots
        if isinstance(value, list):
            return [self.unpack(v, _snapshots) for v in value]
        if not isinstance(value, dict):
            return value
        if '_sourceRef' in value:
            resolved = self.resolve_evidence(value['_sourceRef'], _snapshots)
            quotes = {c['id']: c['quote'] for c in resolved['chunks']}
            chunks = [{**c, 'quote': quotes[c['id']]} for c in value.get('selection', [])]
            result = {**value['metadata'], 'content': resolved['content'], 'chunks': chunks}
            if value.get('hasSelectedText'):
                result['selectedText'] = '\n'.join(c['quote'] for c in chunks)
            return result
        return {k: self.unpack(v, _snapshots) for k, v in value.items()}

    def backfill_source(self, db, source: Dict[str, Any]) -> Dict[str, Any]:
        """Backfill existing source records without mutating existing fields."""
        source_id = source["id"]
        original_url = source.get("originalUrl")
        content = source.get("content", "")

        # Preserve existing snapshotId if present, else compute
        if not source.get("snapshotId"):
            source["snapshotId"] = compute_snapshot_id(source_id, original_url, content)

        if not source.get("contentHash"):
            source["contentHash"] = normalized_content_hash(content)

        if "trustTier" not in source:
            if source.get("origin") == "web":
                domain = (source.get("domain") or "").lower().rstrip(".")
                source["trustTier"] = default_trust_tier(domain)
            else:
                source["trustTier"] = None

        source.setdefault("duplicateOf", None)

        source.setdefault(
            "fetchStats",
            {
                "attempts": 0 if source.get("origin") == "self-authored-fixture" else 1,
                "successes": 0 if source.get("origin") == "self-authored-fixture" else 1,
                "failures": 0,
                "cacheHits": 0,
                "lastOutcome": None if source.get("origin") == "self-authored-fixture" else "success",
                "lastFailure": None,
            },
        )

        # Register snapshot in source_snapshots if not present
        snapshot_row = self.register_snapshot(db, source)

        self._refresh_version_history(db, source)
        return snapshot_row

    def _refresh_version_history(self, db, source):
        """Refresh visible history after ingestion and hide removed versions."""
        history = db.execute(
            "SELECT version, id, captured_at, length(content_hash) FROM source_snapshots WHERE source_id = ? ORDER BY version ASC",
            (source['id'],),
        ).fetchall()
        source['versions'] = [
                {
                    "version": row[0],
                    "snapshotId": row[1],
                    "capturedAt": row[2].isoformat() if hasattr(row[2], "isoformat") else row[2],
                }
                for row in history if row[1] not in source.get('deletedSnapshotIds', [])
            ]
        source['snapshotCount'] = len(source['versions'])

    def sync_source_snapshot(self, db, source: Dict[str, Any]) -> None:
        """Called during store save to ensure latest snapshot is persisted."""
        if not source.get("snapshotId"):
            source["snapshotId"] = compute_snapshot_id(
                source["id"], source.get("originalUrl"), source.get("content", "")
            )
        if not source.get("contentHash"):
            source["contentHash"] = normalized_content_hash(source.get("content", ""))
        record = self.register_snapshot(db, source)
        source.update(snapshotId=record['snapshotId'], contentHash=record['contentHash'], content=record['content'], chunks=record['chunks'], blobId=record.get('blobId'))
        self._refresh_version_history(db, source)

    def log_fetch_attempt(self, attempt: Dict[str, Any], db=None) -> Dict[str, Any]:
        """Append an attempt to source_fetch_log."""
        record = copy.deepcopy(attempt)
        at = record.get("at") or record.get("timestamp") or now()
        record["at"] = at
        fetch_call_id = record.get("fetchCallId", "")
        domain = record.get("domain", "")
        outcome = record.get("outcome", "failure")
        data_json = json.dumps(record, ensure_ascii=False)

        if db is not None:
            db.execute(
                "INSERT INTO source_fetch_log (fetch_call_id, domain, at, outcome, data) VALUES (?, ?, ?, ?, ?)",
                (fetch_call_id, domain, at, outcome, data_json),
            )
        else:
            with self.store.connect() as conn:
                conn.execute(
                    "INSERT INTO source_fetch_log (fetch_call_id, domain, at, outcome, data) VALUES (?, ?, ?, ?, ?)",
                    (fetch_call_id, domain, at, outcome, data_json),
                )
        return record

    def get_recent_failures(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Return the latest N fetch failures."""
        with self.store.connect() as db:
            rows = db.execute(
                "SELECT data FROM source_fetch_log WHERE outcome = 'failure' ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [json.loads(row[0]) for row in rows]

    def get_domain_stats(self) -> Dict[str, Any]:
        """Aggregate crawl statistics per domain."""
        stats: Dict[str, Any] = defaultdict(
            lambda: {
                "totalAttempts": 0,
                "successes": 0,
                "failures": 0,
                "cacheHits": 0,
                "retries": 0,
                "httpStatuses": defaultdict(int),
                "errorCodes": defaultdict(int),
                "failureStages": defaultdict(int),
            }
        )

        with self.store.connect() as db:
            rows = db.execute("SELECT domain, data FROM source_fetch_log ORDER BY id ASC").fetchall()
            for domain, data_str in rows:
                if not domain:
                    continue
                attempt = json.loads(data_str)
                d_stat = stats[domain]
                outcome = attempt.get("outcome")

                if outcome == "cache-hit" or attempt.get("cacheHit"):
                    d_stat["cacheHits"] += 1
                else:
                    d_stat["totalAttempts"] += 1
                    if outcome == "success":
                        d_stat["successes"] += 1
                    else:
                        d_stat["failures"] += 1

                attempt_num = attempt.get("attempt") or attempt.get("attemptNumber", 1)
                if attempt_num > 1:
                    d_stat["retries"] += 1

                status = attempt.get("httpStatus")
                if status is not None:
                    d_stat["httpStatuses"][str(status)] += 1

                err = attempt.get("errorCode")
                if err:
                    d_stat["errorCodes"][err] += 1

                stage = attempt.get("failureStage")
                if stage:
                    d_stat["failureStages"][stage] += 1

        # Convert nested defaultdicts to plain dicts
        result = {}
        for dom, data in stats.items():
            result[dom] = {
                "totalAttempts": data["totalAttempts"],
                "successes": data["successes"],
                "failures": data["failures"],
                "cacheHits": data["cacheHits"],
                "retries": data["retries"],
                "httpStatuses": dict(data["httpStatuses"]),
                "errorCodes": dict(data["errorCodes"]),
                "failureStages": dict(data["failureStages"]),
            }
        return result
