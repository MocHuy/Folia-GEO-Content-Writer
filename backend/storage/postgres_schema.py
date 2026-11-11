from typing import ContextManager, Any, Dict
from contextlib import contextmanager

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

CREATE TABLE IF NOT EXISTS chunk_embeddings (
    chunk_id VARCHAR(128) PRIMARY KEY,
    source_id VARCHAR(128) NOT NULL,
    text_content TEXT NOT NULL,
    embedding BYTEA NOT NULL,
    model_name VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
"""

POSTGRES_TRIGGERS_SQL = """
CREATE OR REPLACE FUNCTION prevent_modification() RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Table is immutable / append-only: % operation not permitted on %', TG_OP, TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS n5_brand_no_mod ON n5_brand_profiles;
CREATE TRIGGER n5_brand_no_mod BEFORE UPDATE OR DELETE ON n5_brand_profiles
    FOR EACH ROW EXECUTE FUNCTION prevent_modification();

DROP TRIGGER IF EXISTS n5_revision_no_mod ON n5_revisions;
CREATE TRIGGER n5_revision_no_mod BEFORE UPDATE OR DELETE ON n5_revisions
    FOR EACH ROW EXECUTE FUNCTION prevent_modification();

DROP TRIGGER IF EXISTS n5_record_no_mod ON n5_records;
CREATE TRIGGER n5_record_no_mod BEFORE UPDATE OR DELETE ON n5_records
    FOR EACH ROW EXECUTE FUNCTION prevent_modification();

DROP TRIGGER IF EXISTS n5_audit_no_mod ON n5_audit;
CREATE TRIGGER n5_audit_no_mod BEFORE UPDATE OR DELETE ON n5_audit
    FOR EACH ROW EXECUTE FUNCTION prevent_modification();

DROP TRIGGER IF EXISTS source_snapshots_no_mod ON source_snapshots;
CREATE TRIGGER source_snapshots_no_mod BEFORE UPDATE OR DELETE ON source_snapshots
    FOR EACH ROW EXECUTE FUNCTION prevent_modification();

DROP TRIGGER IF EXISTS source_fetch_log_no_mod ON source_fetch_log;
CREATE TRIGGER source_fetch_log_no_mod BEFORE UPDATE OR DELETE ON source_fetch_log
    FOR EACH ROW EXECUTE FUNCTION prevent_modification();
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


class PostgresWorkspaceAdapter:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.generation = 0
        self.state: Dict[str, Any] = {}

    @contextmanager
    def connect(self) -> ContextManager[Any]:
        raise NotImplementedError(
            "PostgreSQL runtime connection requires psycopg/SQLAlchemy deployment driver. "
            "Use Store for SQLite development environment."
        )

    def save(self) -> None:
        raise NotImplementedError(
            "PostgreSQL save requires configured production driver."
        )

    @contextmanager
    def atomic_change(self) -> ContextManager[Any]:
        raise NotImplementedError(
            "PostgreSQL atomic_change requires configured production driver."
        )
