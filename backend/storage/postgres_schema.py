import hashlib
import threading
from contextlib import contextmanager

from .workspace import Store
from ..llm.usage_log import USAGE_SCHEMA_SQL
from backend.core.ai_queue import AI_QUEUE_SCHEMA_PG
from backend.security.account_security import SCHEMA as ACCOUNT_SECURITY_SCHEMA

POSTGRES_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS workspace_meta (
    key VARCHAR(128) PRIMARY KEY,
    value JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS articles (
    id VARCHAR(128) PRIMARY KEY,
    position INTEGER NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id VARCHAR(128) PRIMARY KEY,
    position INTEGER NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    username VARCHAR(128) PRIMARY KEY,
    salt BYTEA NOT NULL,
    password_hash BYTEA NOT NULL,
    role VARCHAR(64) NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash BYTEA PRIMARY KEY,
    username VARCHAR(128) NOT NULL REFERENCES users(username) ON DELETE CASCADE,
    expires_at BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS n5_meta (
    key VARCHAR(128) PRIMARY KEY,
    value BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS n5_revisions (
    id VARCHAR(128) PRIMARY KEY,
    article_id VARCHAR(128) NOT NULL,
    version INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS n5_records (
    id VARCHAR(128) PRIMARY KEY,
    kind VARCHAR(64) NOT NULL,
    article_id VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS n5_jobs (
    id VARCHAR(128) PRIMARY KEY,
    kind VARCHAR(64) NOT NULL,
    scope VARCHAR(128) NOT NULL,
    state VARCHAR(64) NOT NULL,
    lease_until DOUBLE PRECISION NOT NULL DEFAULT 0,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS n5_attempts (
    id VARCHAR(128) PRIMARY KEY,
    job_id VARCHAR(128) NOT NULL REFERENCES n5_jobs(id) ON DELETE CASCADE,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS n5_audit (
    seq BIGSERIAL PRIMARY KEY,
    at TIMESTAMPTZ NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS n5_brand_profiles (
    id VARCHAR(128) NOT NULL,
    version INTEGER NOT NULL,
    data JSONB NOT NULL,
    PRIMARY KEY(id, version)
);

CREATE TABLE IF NOT EXISTS source_snapshots (
    id VARCHAR(128) PRIMARY KEY,
    source_id VARCHAR(128) NOT NULL,
    version INTEGER NOT NULL,
    captured_at TIMESTAMPTZ NOT NULL,
    content_hash VARCHAR(128) NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS source_blobs (id VARCHAR(128) PRIMARY KEY, content TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS source_fetch_log (
    id BIGSERIAL PRIMARY KEY,
    fetch_call_id VARCHAR(128) NOT NULL,
    domain VARCHAR(256) NOT NULL,
    at TIMESTAMPTZ NOT NULL,
    outcome VARCHAR(64) NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS b04_inputs (
    key VARCHAR(128) PRIMARY KEY,
    set_id VARCHAR(128) NOT NULL,
    version INTEGER NOT NULL,
    data JSONB NOT NULL,
    UNIQUE(set_id, version)
);

CREATE TABLE IF NOT EXISTS b04_runs (
    id VARCHAR(128) PRIMARY KEY,
    owner VARCHAR(128) NOT NULL,
    token VARCHAR(128) NOT NULL,
    fingerprint VARCHAR(128) NOT NULL UNIQUE,
    input_key VARCHAR(128) NOT NULL,
    status VARCHAR(64) NOT NULL,
    data JSONB NOT NULL,
    UNIQUE(owner, token)
);

CREATE TABLE IF NOT EXISTS b04_set_meta (
    set_id VARCHAR(128) PRIMARY KEY,
    name VARCHAR(200),
    deleted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS prompt_jobs (
    id VARCHAR(64) PRIMARY KEY,
    phase VARCHAR(32) NOT NULL,
    data JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS raw_source_html (
    sha256 TEXT PRIMARY KEY,
    body BYTEA NOT NULL
);

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    chunk_id VARCHAR(128) PRIMARY KEY,
    source_id VARCHAR(128) NOT NULL,
    text_content TEXT NOT NULL,
    embedding BYTEA NOT NULL,
    model_name VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS wordpress_connection (
    id VARCHAR(64) PRIMARY KEY,
    mode VARCHAR(32) NOT NULL,
    site_json TEXT NOT NULL,
    secret_enc TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
"""

POSTGRES_SCHEMA_SQL += '\n' + ';\n'.join(ACCOUNT_SECURITY_SCHEMA) + ';\n'

POSTGRES_TRIGGERS_SQL = """
CREATE OR REPLACE FUNCTION prevent_modification() RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Table is immutable / append-only: % operation not permitted on %', TG_OP, TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'n5_brand_no_mod' AND tgrelid = 'n5_brand_profiles'::regclass) THEN
        CREATE TRIGGER n5_brand_no_mod BEFORE UPDATE OR DELETE ON n5_brand_profiles
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'n5_revision_no_mod' AND tgrelid = 'n5_revisions'::regclass) THEN
        CREATE TRIGGER n5_revision_no_mod BEFORE UPDATE OR DELETE ON n5_revisions
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'n5_record_no_mod' AND tgrelid = 'n5_records'::regclass) THEN
        CREATE TRIGGER n5_record_no_mod BEFORE UPDATE OR DELETE ON n5_records
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'n5_audit_no_mod' AND tgrelid = 'n5_audit'::regclass) THEN
        CREATE TRIGGER n5_audit_no_mod BEFORE UPDATE OR DELETE ON n5_audit
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'source_snapshots_no_mod' AND tgrelid = 'source_snapshots'::regclass) THEN
        CREATE TRIGGER source_snapshots_no_mod BEFORE UPDATE OR DELETE ON source_snapshots
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'source_blobs_no_mod' AND tgrelid = 'source_blobs'::regclass) THEN
        CREATE TRIGGER source_blobs_no_mod BEFORE UPDATE OR DELETE ON source_blobs
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'source_fetch_log_no_mod' AND tgrelid = 'source_fetch_log'::regclass) THEN
        CREATE TRIGGER source_fetch_log_no_mod BEFORE UPDATE OR DELETE ON source_fetch_log
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'llm_calls_no_mod' AND tgrelid = 'llm_calls'::regclass) THEN
        CREATE TRIGGER llm_calls_no_mod BEFORE UPDATE OR DELETE ON llm_calls
            FOR EACH ROW EXECUTE FUNCTION prevent_modification();
    END IF;
END $$;
"""

POSTGRES_INDEXES_SQL = """
CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at);
CREATE INDEX IF NOT EXISTS idx_articles_pos ON articles(position);
CREATE INDEX IF NOT EXISTS idx_sources_pos ON sources(position);
CREATE INDEX IF NOT EXISTS idx_n5_revisions_article ON n5_revisions(article_id);
CREATE INDEX IF NOT EXISTS idx_n5_records_article ON n5_records(article_id, kind);
CREATE INDEX IF NOT EXISTS idx_n5_jobs_scope ON n5_jobs(scope, state);
CREATE INDEX IF NOT EXISTS idx_source_snapshots_source ON source_snapshots(source_id);
CREATE INDEX IF NOT EXISTS idx_source_fetch_log_domain ON source_fetch_log(domain);
"""

POSTGRES_SCHEMA_SQL += USAGE_SCHEMA_SQL
POSTGRES_SCHEMA_SQL += "\n" + AI_QUEUE_SCHEMA_PG


# The repositories use SQLite rowid for insertion order. Keep an explicit
# equivalent in PostgreSQL, including databases created by the old init script.
ORDERED_TABLES = (
    "n5_revisions", "n5_records", "n5_jobs", "n5_attempts",
    "n5_brand_profiles", "b04_inputs", "b04_runs", "prompt_jobs",
)


class PostgresConnection:
    """Adapt parameter placeholders and per-schema serialized write transactions."""

    def __init__(self, connection, lock_key: int = 1):
        self.connection = connection
        self.lock_key = int(lock_key)

    def execute(self, sql, params=None):
        if not isinstance(sql, str):
            return self.connection.execute(sql, params)
        statement = sql.strip().upper()
        if statement == "BEGIN IMMEDIATE":
            # Serialize writes per newsroom schema rather than locking all newsrooms globally.
            return self.connection.execute("SELECT pg_advisory_xact_lock(181823, %s)", (self.lock_key,))
        if statement == "BEGIN":
            return self.connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        return self.connection.execute(sql.replace("?", "%s") if params else sql, params)

    def executemany(self, sql, rows):
        with self.connection.cursor() as cursor:
            cursor.executemany(sql.replace("?", "%s"), rows)


class PostgresWorkspaceAdapter(Store):
    managed_schema = True

    def __init__(self, dsn: str, initial_state=None):
        import zlib
        from .pg_pool import split_dsn_search_path

        self.dsn = dsn
        _, schema = split_dsn_search_path(dsn)
        self._schema_lock_key = 1 if not schema else 1000 + (zlib.crc32(schema.encode("utf-8")) % 2_000_000_000)
        self.lock = threading.RLock()
        self.live_activity = {}
        self._last_sync_check = 0.0
        if initial_state is None:
            self._bootstrap()
        else:
            self._bootstrap(initial_state)

    @contextmanager
    def _connection(self):
        from .pg_pool import acquire_connection

        self.require_open()
        with acquire_connection(self.dsn, connect_timeout=5.0) as connection:
            yield connection

    def _bootstrap(self, initial_state=None):
        with self._connection() as connection:
            # Serialize schema upgrades and fixture seeding across app starts
            # using a transaction-scoped advisory lock (safe for pooled connections).
            connection.execute("SELECT pg_advisory_xact_lock(181823, 2)")
            connection.execute(POSTGRES_SCHEMA_SQL)
            for table in ORDERED_TABLES:
                connection.execute(
                    f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS rowid BIGINT GENERATED BY DEFAULT AS IDENTITY"
                )
            connection.execute(POSTGRES_INDEXES_SQL)
            connection.execute(POSTGRES_TRIGGERS_SQL)
            connection.execute("INSERT INTO n5_meta VALUES ('generation', 0) ON CONFLICT DO NOTHING")
            connection.commit()
        self._initialize(initial_state=initial_state)

    @contextmanager
    def connect(self):
        with self._connection() as connection:
            yield PostgresConnection(connection, lock_key=self._schema_lock_key)

    def save_raw_html(self, snapshot_id, body):
        digest = "sha256:" + hashlib.sha256(body).hexdigest()
        with self.connect() as db:
            db.execute("INSERT INTO raw_source_html VALUES (?, ?) ON CONFLICT DO NOTHING", (digest, body))
        return {"storage": "postgresql", "byteSize": len(body), "sha256": digest}

    def verify_raw_html(self, metadata, db=None):
        digest = metadata["sha256"]
        sql = "SELECT ('sha256:' || encode(sha256(body), 'hex')) = ? FROM raw_source_html WHERE sha256=?"
        if db is not None:
            row = db.execute(sql, (digest, digest)).fetchone()
            return bool(row and row[0])
        with self.connect() as conn:
            row = conn.execute(sql, (digest, digest)).fetchone()
        return bool(row and row[0])
