"""Durable PostgreSQL/SQLite AI job queue and cross-process live activity store.

Enforces global AI concurrency limits, per-user active job quotas, deduplication,
lease-based crash recovery, cancellation, and atomic job claiming
(`FOR UPDATE SKIP LOCKED` on PostgreSQL, `BEGIN IMMEDIATE` on SQLite).
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict, List, Optional
from uuid import uuid4

from backend.api.errors import ApiError

DEFAULT_MAX_CONCURRENT = 4
DEFAULT_MAX_PER_USER = 2
DEFAULT_LEASE_SECONDS = 120.0
DEFAULT_MAX_ATTEMPTS = 3

AI_QUEUE_SCHEMA_PG = """
CREATE TABLE IF NOT EXISTS ai_article_jobs (
    id VARCHAR(128) PRIMARY KEY,
    newsroom_id VARCHAR(128) NOT NULL,
    article_id VARCHAR(128) NOT NULL,
    actor VARCHAR(128) NOT NULL DEFAULT '',
    state VARCHAR(32) NOT NULL,
    priority INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    worker_id VARCHAR(128),
    lease_until DOUBLE PRECISION NOT NULL DEFAULT 0,
    enqueued_at DOUBLE PRECISION NOT NULL,
    started_at DOUBLE PRECISION,
    finished_at DOUBLE PRECISION,
    last_error TEXT
);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_state_order ON ai_article_jobs(state, priority DESC, enqueued_at ASC);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_article ON ai_article_jobs(newsroom_id, article_id, state);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_actor ON ai_article_jobs(actor, state);

CREATE TABLE IF NOT EXISTS ai_live_activity (
    newsroom_id VARCHAR(128) NOT NULL,
    article_id VARCHAR(128) NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    stop_requested INTEGER NOT NULL DEFAULT 0,
    data TEXT NOT NULL,
    PRIMARY KEY (newsroom_id, article_id)
);
"""

AI_QUEUE_SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS ai_article_jobs (
    id TEXT PRIMARY KEY,
    newsroom_id TEXT NOT NULL,
    article_id TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    worker_id TEXT,
    lease_until REAL NOT NULL DEFAULT 0,
    enqueued_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL,
    last_error TEXT
);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_state_order ON ai_article_jobs(state, priority DESC, enqueued_at ASC);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_article ON ai_article_jobs(newsroom_id, article_id, state);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_actor ON ai_article_jobs(actor, state);

CREATE TABLE IF NOT EXISTS ai_live_activity (
    newsroom_id TEXT NOT NULL,
    article_id TEXT NOT NULL,
    updated_at REAL NOT NULL,
    stop_requested INTEGER NOT NULL DEFAULT 0,
    data TEXT NOT NULL,
    PRIMARY KEY (newsroom_id, article_id)
);
"""


def configured_max_concurrent() -> int:
    raw = os.environ.get("FOLIA_AI_MAX_CONCURRENT", "").strip()
    if raw:
        try:
            return max(1, min(16, int(raw)))
        except ValueError:
            pass
    return DEFAULT_MAX_CONCURRENT


def configured_max_per_user() -> int:
    raw = os.environ.get("FOLIA_AI_MAX_PER_USER", "").strip()
    if raw:
        try:
            return max(1, min(10, int(raw)))
        except ValueError:
            pass
    return DEFAULT_MAX_PER_USER


class AIJobQueue:
    """Durable job queue + shared live activity backed by the workspace store (PG or SQLite)."""

    def __init__(
        self,
        store: Any,
        *,
        max_concurrent: Optional[int] = None,
        max_per_user: Optional[int] = None,
        lease_seconds: float = DEFAULT_LEASE_SECONDS,
    ) -> None:
        self.store = store
        self.managed_pg = bool(getattr(store, "managed_schema", False))
        self.max_concurrent = max_concurrent if max_concurrent is not None else configured_max_concurrent()
        self.max_per_user = max_per_user if max_per_user is not None else configured_max_per_user()
        self.lease_seconds = float(lease_seconds)
        self._lock = threading.RLock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self.store.connect() as db:
            if self.managed_pg:
                db.execute(AI_QUEUE_SCHEMA_PG)
            else:
                db.executescript(AI_QUEUE_SCHEMA_SQLITE)

    def _queue_position_locked(self, db: Any, job_id: str) -> int:
        rows = db.execute(
            "SELECT id FROM ai_article_jobs WHERE state='queued' ORDER BY priority DESC, enqueued_at ASC, id ASC"
        ).fetchall()
        for idx, (jid,) in enumerate(rows, start=1):
            if jid == job_id:
                return idx
        return 0

    def enqueue(
        self,
        newsroom_id: str,
        article_id: str,
        *,
        actor: str = "",
        priority: int = 0,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        enforce_user_quota: bool = False,
    ) -> Dict[str, Any]:
        """Enqueue an article idempotently; returns existing active job if already queued/running."""
        now_ts = time.time()
        with self._lock, self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id, state FROM ai_article_jobs WHERE newsroom_id=? AND article_id=? AND state IN ('queued', 'running') LIMIT 1",
                (newsroom_id, article_id),
            ).fetchone()
            if existing:
                jid, state = existing[0], existing[1]
                pos = self._queue_position_locked(db, jid) if state == "queued" else 0
                return {"id": jid, "state": state, "queuePosition": pos, "deduplicated": True}

            if enforce_user_quota and actor:
                active_for_user = db.execute(
                    "SELECT COUNT(*) FROM ai_article_jobs WHERE actor=? AND state IN ('queued', 'running')",
                    (actor,),
                ).fetchone()[0]
                if active_for_user >= self.max_per_user:
                    raise ApiError(
                        429,
                        f"Tài khoản đang có {active_for_user}/{self.max_per_user} bài AI đang xử lý hoặc xếp hàng. Hãy chờ hoàn tất trước khi tạo thêm.",
                    )

            jid = f"aijob-{uuid4().hex[:16]}"
            db.execute(
                """
                INSERT INTO ai_article_jobs (
                    id, newsroom_id, article_id, actor, state, priority,
                    attempts, max_attempts, worker_id, lease_until, enqueued_at
                ) VALUES (?, ?, ?, ?, 'queued', ?, 0, ?, NULL, 0, ?)
                """,
                (jid, newsroom_id, article_id, actor or "", int(priority), int(max_attempts), now_ts),
            )
            pos = self._queue_position_locked(db, jid)
            return {"id": jid, "state": "queued", "queuePosition": pos, "deduplicated": False}

    def reclaim_expired(self, *, now_ts: Optional[float] = None) -> Dict[str, int]:
        """Reclaim running jobs whose worker lease expired (crash/restart recovery)."""
        ts = now_ts if now_ts is not None else time.time()
        requeued = 0
        failed = 0
        with self._lock, self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute(
                "SELECT id, attempts, max_attempts FROM ai_article_jobs WHERE state='running' AND lease_until > 0 AND lease_until < ?",
                (ts,),
            ).fetchall()
            for jid, attempts, max_attempts in rows:
                if attempts < max_attempts:
                    db.execute(
                        "UPDATE ai_article_jobs SET state='queued', worker_id=NULL, lease_until=0 WHERE id=?",
                        (jid,),
                    )
                    requeued += 1
                else:
                    db.execute(
                        "UPDATE ai_article_jobs SET state='failed', worker_id=NULL, lease_until=0, finished_at=?, last_error=? WHERE id=?",
                        (ts, "Worker hết thời gian giữ phiên xử lý.", jid),
                    )
                    failed += 1
        return {"requeued": requeued, "failed": failed}

    def claim_next(self, worker_id: str, *, limit: int = 1, now_ts: Optional[float] = None) -> List[Dict[str, Any]]:
        """Atomically claim up to `limit` queued jobs while respecting global `max_concurrent`."""
        ts = now_ts if now_ts is not None else time.time()
        self.reclaim_expired(now_ts=ts)
        claimed: List[Dict[str, Any]] = []
        with self._lock, self.store.connect() as db:
            if not self.managed_pg:
                db.execute("BEGIN IMMEDIATE")
            running_count = db.execute(
                "SELECT COUNT(*) FROM ai_article_jobs WHERE state='running'"
            ).fetchone()[0]
            slots = max(0, min(int(limit), self.max_concurrent - int(running_count)))
            if slots <= 0:
                return []
            if self.managed_pg:
                rows = db.execute(
                    """
                    SELECT id, newsroom_id, article_id, actor, priority, attempts, max_attempts
                    FROM ai_article_jobs
                    WHERE state='queued'
                    ORDER BY priority DESC, enqueued_at ASC, id ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT ?
                    """,
                    (slots,),
                ).fetchall()
            else:
                rows = db.execute(
                    """
                    SELECT id, newsroom_id, article_id, actor, priority, attempts, max_attempts
                    FROM ai_article_jobs
                    WHERE state='queued'
                    ORDER BY priority DESC, enqueued_at ASC, id ASC
                    LIMIT ?
                    """,
                    (slots,),
                ).fetchall()
            lease_until = ts + self.lease_seconds
            for row in rows:
                jid, nr_id, art_id, actor, prio, attempts, max_attempts = row
                db.execute(
                    """
                    UPDATE ai_article_jobs
                    SET state='running', worker_id=?, lease_until=?, started_at=COALESCE(started_at, ?), attempts=attempts+1
                    WHERE id=? AND state='queued'
                    """,
                    (worker_id, lease_until, ts, jid),
                )
                claimed.append(
                    {
                        "id": jid,
                        "newsroomId": nr_id,
                        "articleId": art_id,
                        "actor": actor,
                        "priority": prio,
                        "attempts": attempts + 1,
                        "maxAttempts": max_attempts,
                    }
                )
        return claimed

    def renew_lease(self, job_id: str, worker_id: str) -> None:
        with self._lock, self.store.connect() as db:
            db.execute(
                "UPDATE ai_article_jobs SET lease_until=? WHERE id=? AND worker_id=? AND state='running'",
                (time.time() + self.lease_seconds, job_id, worker_id),
            )

    def requeue(self, job_id: str, worker_id: str, *, reset_attempts: bool = True, error: Optional[str] = None) -> None:
        """Return a multi-tick active article back to the queue for its next stage tick."""
        with self._lock, self.store.connect() as db:
            if reset_attempts:
                db.execute(
                    "UPDATE ai_article_jobs SET state='queued', worker_id=NULL, lease_until=0, attempts=0, last_error=? WHERE id=? AND worker_id=? AND state='running'",
                    (error, job_id, worker_id),
                )
            else:
                db.execute(
                    "UPDATE ai_article_jobs SET state='queued', worker_id=NULL, lease_until=0, last_error=? WHERE id=? AND worker_id=? AND state='running'",
                    (error, job_id, worker_id),
                )

    def complete(self, job_id: str, worker_id: str) -> None:
        with self._lock, self.store.connect() as db:
            db.execute(
                "UPDATE ai_article_jobs SET state='completed', worker_id=NULL, lease_until=0, finished_at=? WHERE id=? AND worker_id=?",
                (time.time(), job_id, worker_id),
            )

    def fail(self, job_id: str, worker_id: str, error: str = "") -> None:
        with self._lock, self.store.connect() as db:
            db.execute(
                "UPDATE ai_article_jobs SET state='failed', worker_id=NULL, lease_until=0, finished_at=?, last_error=? WHERE id=? AND worker_id=?",
                (time.time(), (error or "")[:500], job_id, worker_id),
            )

    def cancel(self, newsroom_id: str, article_id: str) -> int:
        now_ts = time.time()
        with self._lock, self.store.connect() as db:
            cur = db.execute(
                "UPDATE ai_article_jobs SET state='cancelled', worker_id=NULL, lease_until=0, finished_at=? WHERE newsroom_id=? AND article_id=? AND state IN ('queued', 'running')",
                (now_ts, newsroom_id, article_id),
            )
            return cur.rowcount or 0

    def queue_positions(self, newsroom_id: Optional[str] = None) -> Dict[str, int]:
        """Return 1-based global queue positions keyed by article_id (filtered by newsroom if set)."""
        with self._lock, self.store.connect() as db:
            rows = db.execute(
                "SELECT newsroom_id, article_id FROM ai_article_jobs WHERE state='queued' ORDER BY priority DESC, enqueued_at ASC, id ASC"
            ).fetchall()
        positions: Dict[str, int] = {}
        for idx, (nr_id, art_id) in enumerate(rows, start=1):
            if newsroom_id is None or nr_id == newsroom_id:
                positions[art_id] = idx
        return positions

    def stats(self) -> Dict[str, Any]:
        with self._lock, self.store.connect() as db:
            rows = db.execute("SELECT state, COUNT(*) FROM ai_article_jobs GROUP BY state").fetchall()
            workers = db.execute(
                "SELECT COUNT(DISTINCT worker_id) FROM ai_article_jobs WHERE state='running' AND worker_id IS NOT NULL"
            ).fetchone()[0]
        counts = {state: int(cnt) for state, cnt in rows}
        return {
            "queued": counts.get("queued", 0),
            "running": counts.get("running", 0),
            "completed": counts.get("completed", 0),
            "failed": counts.get("failed", 0),
            "cancelled": counts.get("cancelled", 0),
            "maxConcurrent": self.max_concurrent,
            "maxPerUser": self.max_per_user,
            "activeWorkers": int(workers or 0),
        }

    # --- Cross-process live activity persistence ---

    def upsert_live_activity(self, newsroom_id: str, article_id: str, payload: Optional[Dict[str, Any]]) -> None:
        encoded = json.dumps(payload or {}, ensure_ascii=False)
        now_ts = time.time()
        with self._lock, self.store.connect() as db:
            db.execute(
                """
                INSERT INTO ai_live_activity (newsroom_id, article_id, updated_at, stop_requested, data)
                VALUES (?, ?, ?, 0, ?)
                ON CONFLICT (newsroom_id, article_id) DO UPDATE SET
                    updated_at=excluded.updated_at,
                    data=excluded.data
                """,
                (newsroom_id, article_id, now_ts, encoded),
            )

    def get_live_activity(self, newsroom_id: str, article_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self.store.connect() as db:
            row = db.execute(
                "SELECT data, stop_requested FROM ai_live_activity WHERE newsroom_id=? AND article_id=?",
                (newsroom_id, article_id),
            ).fetchone()
        if not row:
            return None
        try:
            data = json.loads(row[0]) if row[0] else {}
        except ValueError:
            data = {}
        if row[1]:
            data["stopRequested"] = True
        return data

    def request_stop(self, newsroom_id: str, article_id: str) -> None:
        now_ts = time.time()
        with self._lock, self.store.connect() as db:
            db.execute(
                """
                INSERT INTO ai_live_activity (newsroom_id, article_id, updated_at, stop_requested, data)
                VALUES (?, ?, ?, 1, '{}')
                ON CONFLICT (newsroom_id, article_id) DO UPDATE SET
                    updated_at=excluded.updated_at,
                    stop_requested=1
                """,
                (newsroom_id, article_id, now_ts),
            )

    def is_stop_requested(self, newsroom_id: str, article_id: str) -> bool:
        with self._lock, self.store.connect() as db:
            row = db.execute(
                "SELECT stop_requested FROM ai_live_activity WHERE newsroom_id=? AND article_id=?",
                (newsroom_id, article_id),
            ).fetchone()
        return bool(row and row[0])

    def clear_live_activity(self, newsroom_id: str, article_id: str) -> None:
        with self._lock, self.store.connect() as db:
            db.execute(
                "DELETE FROM ai_live_activity WHERE newsroom_id=? AND article_id=?",
                (newsroom_id, article_id),
            )
