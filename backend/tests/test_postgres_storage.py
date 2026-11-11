import sqlite3
import pytest
from backend.storage.postgres_schema import (
    POSTGRES_SCHEMA_SQL,
    POSTGRES_TRIGGERS_SQL,
    POSTGRES_INDEXES_SQL,
    PostgresWorkspaceAdapter,
)
from backend.storage.export_to_postgres import export_sqlite_to_postgres_sql
from backend.storage.factory import get_workspace_store
from backend.storage.workspace import Store


def test_postgres_schema_definitions():
    assert "CREATE TABLE IF NOT EXISTS workspace_meta" in POSTGRES_SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS articles" in POSTGRES_SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS sources" in POSTGRES_SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS users" in POSTGRES_SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS sessions" in POSTGRES_SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS n5_revisions" in POSTGRES_SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS n5_brand_profiles" in POSTGRES_SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS chunk_embeddings" in POSTGRES_SCHEMA_SQL
    assert "prevent_modification" in POSTGRES_TRIGGERS_SQL
    assert "idx_sessions_expiry" in POSTGRES_INDEXES_SQL


def test_export_sqlite_to_postgres(tmp_path):
    db_file = tmp_path / "test_workspace.sqlite3"
    conn = sqlite3.connect(db_file)
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE workspace_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT INTO workspace_meta VALUES ('schemaVersion', '3');
        CREATE TABLE users (username TEXT PRIMARY KEY, salt BLOB NOT NULL, password_hash BLOB NOT NULL, role TEXT NOT NULL);
        INSERT INTO users VALUES ('admin', X'010203', X'040506', 'admin');
    """)
    conn.commit()
    conn.close()

    dump = export_sqlite_to_postgres_sql(str(db_file))
    assert "BEGIN;" in dump
    assert "COMMIT;" in dump
    assert "INSERT INTO workspace_meta" in dump
    assert "INSERT INTO users" in dump
    assert "'\\x010203'::bytea" in dump


def test_storage_factory(tmp_path, monkeypatch):
    sqlite_target = tmp_path / "local.sqlite3"
    store = get_workspace_store(str(sqlite_target))
    assert isinstance(store, Store)

    monkeypatch.setattr(PostgresWorkspaceAdapter, "_bootstrap", lambda self: None)
    pg_store = get_workspace_store("postgresql://user:pass@localhost:5432/folio")
    assert isinstance(pg_store, PostgresWorkspaceAdapter)
