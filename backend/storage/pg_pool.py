"""Lightweight bounded PostgreSQL connection pool shared across newsroom schemas.

Designed for Supabase Session Pooler (limited max connections) and standard
PostgreSQL without requiring third-party pooling dependencies.
"""

from __future__ import annotations

import os
import re
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, Optional, Tuple
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

SCHEMA_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SEARCH_PATH_OPT_RE = re.compile(r"(?:^|\s)-c\s+search_path=([^\s]+)")

DEFAULT_POOL_MAX = 10
DEFAULT_WAIT_TIMEOUT = 15.0
DEFAULT_IDLE_TTL = 240.0


def split_dsn_search_path(dsn: str) -> Tuple[str, Optional[str]]:
    """Separate `-c search_path=<schema>` from a PostgreSQL DSN so all schemas share one pool."""
    parts = urlsplit(dsn.strip())
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    schema: Optional[str] = None
    cleaned_pairs = []
    for key, value in pairs:
        if key == "options":
            match = SEARCH_PATH_OPT_RE.search(value)
            if match:
                candidate = match.group(1).strip().strip('"')
                if SCHEMA_NAME_RE.fullmatch(candidate):
                    schema = candidate
                remainder = SEARCH_PATH_OPT_RE.sub("", value).strip()
                if remainder:
                    cleaned_pairs.append((key, remainder))
                continue
        cleaned_pairs.append((key, value))
    base_query = urlencode(cleaned_pairs, quote_via=quote)
    base_dsn = urlunsplit((parts.scheme, parts.netloc, parts.path, base_query, parts.fragment))
    return base_dsn, schema


def _configured_max_size() -> int:
    raw = os.environ.get("FOLIA_PG_POOL_MAX", "").strip()
    if raw:
        try:
            return max(1, min(64, int(raw)))
        except ValueError:
            pass
    return DEFAULT_POOL_MAX


def _is_connection_usable(conn: Any) -> bool:
    if conn is None:
        return False
    if getattr(conn, "closed", False) or getattr(conn, "broken", False):
        return False
    return True


def _reset_connection_transaction(conn: Any) -> bool:
    """Rollback any open/failed transaction before returning a connection to the pool."""
    if not _is_connection_usable(conn):
        return False
    try:
        info = getattr(conn, "info", None)
        status = getattr(info, "transaction_status", None)
        # psycopg TransactionStatus: IDLE == 0
        if status is not None and int(status) != 0:
            conn.rollback()
        return _is_connection_usable(conn)
    except Exception:
        return False


def _close_quietly(conn: Any) -> None:
    try:
        conn.close()
    except Exception:
        pass


class _PooledEntry:
    __slots__ = ("conn", "search_path", "last_used")

    def __init__(self, conn: Any, search_path: Optional[str] = None) -> None:
        self.conn = conn
        self.search_path = search_path
        self.last_used = time.monotonic()


class PgConnectionPool:
    """Thread-safe bounded pool for one canonical PostgreSQL DSN."""

    def __init__(
        self,
        base_dsn: str,
        *,
        max_size: Optional[int] = None,
        connect_timeout: float = 5.0,
        wait_timeout: float = DEFAULT_WAIT_TIMEOUT,
        idle_ttl: float = DEFAULT_IDLE_TTL,
        connect_fn: Optional[Callable[..., Any]] = None,
    ) -> None:
        self.base_dsn = base_dsn
        self.max_size = max(1, int(max_size or _configured_max_size()))
        self.connect_timeout = connect_timeout
        self.wait_timeout = wait_timeout
        self.idle_ttl = idle_ttl
        self._connect_fn = connect_fn
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._idle: list[_PooledEntry] = []
        self._created = 0
        self._active = 0
        self._waiters = 0
        self._closed = False
        # Observability counters
        self._total_checkouts = 0
        self._total_connects = 0
        self._total_errors = 0
        self._total_wait_ms = 0.0
        self._total_checkout_ms = 0.0

    def _open_new(self) -> _PooledEntry:
        if self._connect_fn is not None:
            conn = self._connect_fn(self.base_dsn, connect_timeout=self.connect_timeout)
        else:
            import psycopg
            from psycopg.types.json import set_json_loads

            conn = psycopg.connect(self.base_dsn, connect_timeout=self.connect_timeout)
            set_json_loads(lambda value: value.decode("utf-8"), context=conn)
        with self._lock:
            self._total_connects += 1
        return _PooledEntry(conn, search_path=None)

    def _apply_search_path(self, entry: _PooledEntry, target_schema: Optional[str]) -> None:
        if entry.search_path == target_schema:
            return
        if target_schema is None:
            entry.conn.execute('SET search_path TO "$user", public')
        else:
            if not SCHEMA_NAME_RE.fullmatch(target_schema):
                raise ValueError(f"Invalid PostgreSQL schema name: {target_schema!r}")
            entry.conn.execute(f'SET search_path TO "{target_schema}"')
        # Keep the connection IDLE after setting session search_path.
        if getattr(entry.conn, "autocommit", False) is False:
            entry.conn.commit()
        entry.search_path = target_schema

    def _pop_idle(self, target_schema: Optional[str]) -> Optional[_PooledEntry]:
        """Prefer an idle connection already pinned to target_schema (caller holds self._lock)."""
        for idx in range(len(self._idle) - 1, -1, -1):
            if self._idle[idx].search_path == target_schema:
                return self._idle.pop(idx)
        return self._idle.pop() if self._idle else None

    def _checkout(self, target_schema: Optional[str]) -> _PooledEntry:
        started = time.monotonic()
        deadline = started + self.wait_timeout
        while True:
            entry: Optional[_PooledEntry] = None
            should_create = False
            with self._cond:
                if self._closed:
                    raise RuntimeError("PostgreSQL connection pool is closed.")
                entry = self._pop_idle(target_schema)
                if entry is None:
                    if self._created < self.max_size:
                        self._created += 1
                        should_create = True
                    else:
                        self._waiters += 1
                        try:
                            while not self._closed and not self._idle and self._created >= self.max_size:
                                remaining = deadline - time.monotonic()
                                if remaining <= 0:
                                    self._total_errors += 1
                                    raise TimeoutError(
                                        f"Hết thời gian chờ kết nối PostgreSQL từ pool ({self.max_size} kết nối đang bận)."
                                    )
                                self._cond.wait(timeout=min(remaining, 0.25))
                            if self._closed:
                                raise RuntimeError("PostgreSQL connection pool is closed.")
                            entry = self._pop_idle(target_schema)
                            if entry is None and self._created < self.max_size:
                                self._created += 1
                                should_create = True
                        finally:
                            self._waiters = max(0, self._waiters - 1)
                if entry is not None or should_create:
                    self._active += 1
                    self._total_checkouts += 1

            if should_create:
                try:
                    entry = self._open_new()
                except BaseException:
                    with self._cond:
                        self._created = max(0, self._created - 1)
                        self._active = max(0, self._active - 1)
                        self._total_errors += 1
                        self._cond.notify()
                    raise
            elif entry is None:
                continue

            now_ts = time.monotonic()
            expired = (now_ts - entry.last_used) > self.idle_ttl
            if expired or not _is_connection_usable(entry.conn):
                _close_quietly(entry.conn)
                with self._cond:
                    self._created = max(0, self._created - 1)
                    self._active = max(0, self._active - 1)
                    self._cond.notify()
                continue

            try:
                self._apply_search_path(entry, target_schema)
            except BaseException:
                _close_quietly(entry.conn)
                with self._cond:
                    self._created = max(0, self._created - 1)
                    self._active = max(0, self._active - 1)
                    self._total_errors += 1
                    self._cond.notify()
                raise

            wait_ms = (time.monotonic() - started) * 1000.0
            with self._lock:
                self._total_wait_ms += wait_ms
            return entry

    def _checkin(self, entry: _PooledEntry, *, failed: bool = False) -> None:
        usable = (not failed) and _reset_connection_transaction(entry.conn)
        with self._cond:
            self._active = max(0, self._active - 1)
            if usable and not self._closed:
                entry.last_used = time.monotonic()
                self._idle.append(entry)
                self._cond.notify()
                return
            self._created = max(0, self._created - 1)
            self._cond.notify()
        _close_quietly(entry.conn)

    @contextmanager
    def connection(self, target_schema: Optional[str] = None) -> Iterator[Any]:
        entry = self._checkout(target_schema)
        used_start = time.monotonic()
        failed = False
        try:
            yield entry.conn
            if not getattr(entry.conn, "autocommit", False):
                info = getattr(entry.conn, "info", None)
                status = getattr(info, "transaction_status", None)
                # psycopg TransactionStatus: INTRANS == 2, INERROR == 3
                if status is None or int(status) == 2:
                    entry.conn.commit()
                elif int(status) == 3:
                    entry.conn.rollback()
        except BaseException:
            failed = True
            if _is_connection_usable(entry.conn):
                try:
                    entry.conn.rollback()
                    failed = False
                except Exception:
                    failed = True
            with self._lock:
                self._total_errors += 1
            raise
        finally:
            elapsed_ms = (time.monotonic() - used_start) * 1000.0
            with self._lock:
                self._total_checkout_ms += elapsed_ms
            self._checkin(entry, failed=failed)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            checkouts = self._total_checkouts
            return {
                "maxSize": self.max_size,
                "created": self._created,
                "active": self._active,
                "idle": len(self._idle),
                "waiters": self._waiters,
                "totalCheckouts": checkouts,
                "totalConnects": self._total_connects,
                "totalErrors": self._total_errors,
                "avgWaitMs": round(self._total_wait_ms / checkouts, 2) if checkouts else 0.0,
                "avgCheckoutMs": round(self._total_checkout_ms / checkouts, 2) if checkouts else 0.0,
            }

    def close(self) -> None:
        with self._cond:
            self._closed = True
            drained = list(self._idle)
            self._idle.clear()
            self._created = max(0, self._created - len(drained))
            self._cond.notify_all()
        for entry in drained:
            _close_quietly(entry.conn)


_REGISTRY_LOCK = threading.Lock()
_POOLS: Dict[str, PgConnectionPool] = {}


def get_pool(dsn: str, *, max_size: Optional[int] = None, connect_timeout: float = 5.0) -> Tuple[PgConnectionPool, Optional[str]]:
    """Return the shared PgConnectionPool for the canonical base DSN and extracted search_path."""
    base_dsn, schema = split_dsn_search_path(dsn)
    with _REGISTRY_LOCK:
        pool = _POOLS.get(base_dsn)
        if pool is None or pool._closed:
            pool = PgConnectionPool(base_dsn, max_size=max_size, connect_timeout=connect_timeout)
            _POOLS[base_dsn] = pool
    return pool, schema


@contextmanager
def acquire_connection(dsn: str, *, connect_timeout: float = 5.0) -> Iterator[Any]:
    """Acquire a pooled PostgreSQL connection with the DSN's search_path applied."""
    pool, schema = get_pool(dsn, connect_timeout=connect_timeout)
    with pool.connection(schema) as conn:
        yield conn


def pg_pool_metrics() -> Dict[str, Any]:
    """Return aggregated live pool metrics for admin system monitoring."""
    with _REGISTRY_LOCK:
        pools = list(_POOLS.values())
    if not pools:
        return {
            "poolCount": 0,
            "maxSize": _configured_max_size(),
            "created": 0,
            "active": 0,
            "idle": 0,
            "waiters": 0,
            "totalCheckouts": 0,
            "totalConnects": 0,
            "totalErrors": 0,
            "avgWaitMs": 0.0,
            "avgCheckoutMs": 0.0,
        }
    entries = [p.stats() for p in pools]
    total_checkouts = sum(e["totalCheckouts"] for e in entries)
    weighted_wait = sum(e["avgWaitMs"] * e["totalCheckouts"] for e in entries)
    weighted_use = sum(e["avgCheckoutMs"] * e["totalCheckouts"] for e in entries)
    return {
        "poolCount": len(entries),
        "maxSize": sum(e["maxSize"] for e in entries),
        "created": sum(e["created"] for e in entries),
        "active": sum(e["active"] for e in entries),
        "idle": sum(e["idle"] for e in entries),
        "waiters": sum(e["waiters"] for e in entries),
        "totalCheckouts": total_checkouts,
        "totalConnects": sum(e["totalConnects"] for e in entries),
        "totalErrors": sum(e["totalErrors"] for e in entries),
        "avgWaitMs": round(weighted_wait / total_checkouts, 2) if total_checkouts else 0.0,
        "avgCheckoutMs": round(weighted_use / total_checkouts, 2) if total_checkouts else 0.0,
    }


def close_all_pools() -> None:
    """Close and clear all registered pools (used on shutdown and test cleanup)."""
    with _REGISTRY_LOCK:
        pools = list(_POOLS.values())
        _POOLS.clear()
    for pool in pools:
        pool.close()
