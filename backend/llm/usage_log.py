"""Admin-only operational metadata for model calls, independent of article traces."""
import math
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from uuid import UUID, uuid4


USAGE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS llm_calls (
    id TEXT PRIMARY KEY,
    at_ms BIGINT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    operation TEXT NOT NULL,
    status TEXT NOT NULL,
    error_code TEXT,
    http_status INTEGER,
    input_tokens BIGINT,
    output_tokens BIGINT,
    total_tokens BIGINT,
    request_count INTEGER NOT NULL,
    latency_ms BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_llm_calls_at ON llm_calls(at_ms, id);
"""
SQLITE_TRIGGERS_SQL = """
CREATE TRIGGER IF NOT EXISTS llm_calls_no_update BEFORE UPDATE ON llm_calls
    BEGIN SELECT RAISE(ABORT, 'llm_calls is append-only'); END;
CREATE TRIGGER IF NOT EXISTS llm_calls_no_delete BEFORE DELETE ON llm_calls
    BEGIN SELECT RAISE(ABORT, 'llm_calls is append-only'); END;
"""
RANGES = {"24h": (24, 1), "7d": (7 * 24, 24), "30d": (30 * 24, 24)}
HOUR_MS = 3_600_000
RECENT_LIMIT = 8
PAGE_SIZE = 50
CALL_STATUSES = {"all", "success", "error", "blocked"}
SELECT_CALLS = """SELECT id, at_ms, provider, model, operation, status, error_code, http_status,
                         input_tokens, output_tokens, total_tokens, request_count, latency_ms FROM llm_calls"""
NEWEST_FIRST = " ORDER BY at_ms DESC, id DESC"
COLUMNS = (
    "id", "atMs", "provider", "model", "operation", "status", "errorCode", "httpStatus",
    "inputTokens", "outputTokens", "totalTokens", "requestCount", "latencyMs",
)
TOKEN_FIELDS = ("inputTokens", "outputTokens", "totalTokens")


def token_counts(usage):
    usage = usage if isinstance(usage, dict) else {}
    result = {}
    for name, key in zip(TOKEN_FIELDS, ("prompt_tokens", "completion_tokens", "total_tokens")):
        value = usage.get(key)
        result[name] = value if type(value) is int and 0 <= value <= 2**63 - 1 else None
    return result


def iso_timestamp(milliseconds, zone=timezone.utc):
    return datetime.fromtimestamp(milliseconds / 1000, zone).isoformat(timespec="milliseconds")


def call_row(row, zone=timezone.utc):
    at = row.pop("atMs")
    return dict(row, at=iso_timestamp(at, zone))


def parse_cursor(value):
    end, at, id_ = value.split(":")
    if any(not part.isascii() or not part.isdecimal() or len(part) > 18 for part in (end, at)):
        raise ValueError("invalid cursor")
    if str(UUID(id_)) != id_ or int(at) > int(end):
        raise ValueError("invalid cursor")
    return int(end), int(at), id_


class Counts:
    def __init__(self):
        self.calls = self.requests = self.errors = self.blocked = self.missing_usage = 0
        self.tokens = dict.fromkeys(TOKEN_FIELDS)

    def add(self, row):
        if not row["requestCount"]:
            self.blocked += 1
            return
        self.calls += 1
        self.requests += row["requestCount"]
        self.errors += row["status"] == "error"
        self.missing_usage += any(row[key] is None for key in TOKEN_FIELDS)
        for key in TOKEN_FIELDS:
            if row[key] is not None:
                self.tokens[key] = (self.tokens[key] or 0) + row[key]

    def report(self):
        return dict(calls=self.calls, requests=self.requests, errors=self.errors, blocked=self.blocked,
                    missingUsage=self.missing_usage, **self.tokens)


class UsageLog:
    def __init__(self, store, clock=time.time):
        self.store = store
        self.clock = clock
        if not store.managed_schema:
            with store.connect() as db:
                db.executescript(USAGE_SCHEMA_SQL + SQLITE_TRIGGERS_SQL)

    def record(self, event):
        with self.store.connect() as db:
            db.execute(
                """INSERT INTO llm_calls (id, at_ms, provider, model, operation, status, error_code,
                   http_status, input_tokens, output_tokens, total_tokens, request_count, latency_ms)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (str(uuid4()), int(self.clock() * 1000), *(event[key] for key in COLUMNS[2:])),
            )

    def _bounds(self, window, end=None):
        if end is None:
            end = int(self.clock() * 1000)
        return end - RANGES[window][0] * HOUR_MS, end

    def report(self, window, tz=0):
        bucket_hours = RANGES[window][1]
        start, end = self._bounds(window)
        offset = tz * 60_000
        zone = timezone(timedelta(minutes=tz))
        interval = bucket_hours * HOUR_MS
        overall = Counts()
        buckets = {at: Counts() for at in range((start + offset) // interval * interval, end + offset + 1, interval)}
        hours = [Counts() for _ in range(24)]
        models, operations = defaultdict(Counts), defaultdict(Counts)
        latencies = []
        recent = []
        with self.store.connect() as db:
            for values in db.execute(SELECT_CALLS + " WHERE at_ms BETWEEN ? AND ?" + NEWEST_FIRST, (start, end)):
                row = dict(zip(COLUMNS, values))
                local_at = row["atMs"] + offset
                overall.add(row)
                buckets[local_at // interval * interval].add(row)
                hours[local_at // HOUR_MS % 24].add(row)
                models[row["provider"], row["model"]].add(row)
                operations[row["operation"]].add(row)
                if row["requestCount"]:
                    latencies.append(row["latencyMs"])
                if len(recent) < RECENT_LIMIT:
                    recent.append(call_row(row))
        latencies.sort()
        return dict(
            range=window, fromAt=iso_timestamp(start), toAt=iso_timestamp(end), bucketHours=bucket_hours,
            summary=dict(overall.report(), medianLatencyMs=median(latencies) if latencies else None,
                         p95LatencyMs=latencies[math.ceil(len(latencies) * .95) - 1] if latencies else None),
            byTime=[dict(at=iso_timestamp(at - offset, zone), **counts.report()) for at, counts in buckets.items()],
            byHourOfDay=[dict(hour=hour, **counts.report()) for hour, counts in enumerate(hours)],
            byModel=[dict(provider=provider, model=model, **counts.report())
                     for (provider, model), counts in sorted(models.items(), key=lambda item: (-item[1].calls, item[0]))],
            byOperation=[dict(operation=operation, **counts.report())
                         for operation, counts in sorted(operations.items(), key=lambda item: (-item[1].calls, item[0]))],
            recent=recent, recentLimit=RECENT_LIMIT,
        )

    def calls(self, window, tz=0, status="all", q="", before=None, limit=PAGE_SIZE):
        # Rolling windows use elapsed time regardless of timezone. Freeze the end across pages.
        start, end = self._bounds(window, before[0] if before else None)
        clauses = ["at_ms BETWEEN ? AND ?"]
        params = [start, end]
        if status != "all":
            clauses.append("status = ?")
            params.append(status)
        if before is not None:
            _, at, row_id = before
            clauses.append("(at_ms, id) < (?, ?)")
            params.extend((at, row_id))
        with self.store.connect() as db:
            if q:
                # Bind the whole pattern; search only metadata, with wildcards treated literally.
                fields = ("operation", "model", "error_code")
                if isinstance(db, sqlite3.Connection):
                    # SQLite's built-in LOWER only folds ASCII.
                    db.create_function("usage_casefold", 1, lambda value: value.casefold() if value else value)
                    fold = "usage_casefold"
                    q = q.casefold()
                else:
                    fold = "LOWER"
                term = q.replace("!", "!!").replace("%", "!%").replace("_", "!_")
                pattern = f"%{term}%"
                clauses.append("(" + " OR ".join(f"{fold}({field}) LIKE {fold}(?) ESCAPE '!'" for field in fields) + ")")
                params.extend([pattern] * len(fields))
            rows = db.execute(SELECT_CALLS + " WHERE " + " AND ".join(clauses) + NEWEST_FIRST + " LIMIT ?",
                              (*params, limit + 1)).fetchall()
        zone = timezone(timedelta(minutes=tz))
        cursor = f"{end}:{rows[limit - 1][1]}:{rows[limit - 1][0]}" if len(rows) > limit else None
        return dict(calls=[call_row(dict(zip(COLUMNS, row)), zone) for row in rows[:limit]], nextCursor=cursor)
