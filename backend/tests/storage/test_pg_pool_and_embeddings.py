"""Offline tests for bounded PostgreSQL connection pooling and Upstage Solar Embedding 2 caching."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from backend.domains.knowledge.retrieval.pgvector_store import PgVectorStore
from backend.domains.knowledge.retrieval.provider import (
    EmbeddingProviderFactory,
    UpstageEmbeddingProvider,
    _UPSTAGE_PROVIDERS,
)
from backend.domains.knowledge.retrieval.vector_store import clear_pgvector_store_cache, create_vector_store
from backend.storage.pg_pool import (
    PgConnectionPool,
    close_all_pools,
    get_pool,
    pg_pool_metrics,
    split_dsn_search_path,
)


class _FakeInfo:
    def __init__(self):
        self.transaction_status = 0  # IDLE


class _FakeConn:
    def __init__(self, dsn, *, fail_on_execute=False):
        self.dsn = dsn
        self.closed = False
        self.broken = False
        self.autocommit = False
        self.info = _FakeInfo()
        self.queries = []
        self.commits = 0
        self.rollbacks = 0
        self._fail_on_execute = fail_on_execute

    def execute(self, sql, params=None):
        if self._fail_on_execute and "SET search_path" not in sql:
            self.info.transaction_status = 3
            raise RuntimeError("boom")
        self.queries.append((sql, params))
        self.info.transaction_status = 2
        return _FakeCursor(sql, params)

    def cursor(self):
        return _FakeCursorContext(self)

    def commit(self):
        self.commits += 1
        self.info.transaction_status = 0

    def rollback(self):
        self.rollbacks += 1
        self.info.transaction_status = 0

    def close(self):
        self.closed = True


class _FakeCursor:
    def __init__(self, sql="", params=None):
        self.sql = sql
        self.params = params
        self.rowcount = 1

    def fetchone(self):
        if "pg_type" in self.sql:
            return ("extensions",)
        if "SELECT dim FROM chunk_pgvectors" in self.sql:
            return (3,)
        return None

    def fetchall(self):
        if "embedding::text" in self.sql:
            return [("c1", "[1.0, 0.0, 0.0]")]
        return []


class _FakeCursorContext:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def executemany(self, sql, rows):
        self.conn.queries.append((sql, list(rows)))


def test_split_dsn_search_path_shares_base_pool_across_newsrooms():
    base = "postgresql://postgres.ref:pw@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
    nr_a = base + "&options=-c%20search_path%3Dfolio_newsroom_aaa111"
    nr_b = base + "&options=-c%20search_path%3Dfolio_newsroom_bbb222"

    b0, s0 = split_dsn_search_path(base)
    b1, s1 = split_dsn_search_path(nr_a)
    b2, s2 = split_dsn_search_path(nr_b)
    assert b0 == b1 == b2
    assert s0 is None
    assert s1 == "folio_newsroom_aaa111"
    assert s2 == "folio_newsroom_bbb222"


def test_pg_pool_bounds_connections_across_concurrent_newsroom_schemas():
    created_conns = []
    lock = threading.Lock()

    def connect_fn(dsn, connect_timeout=5.0):
        conn = _FakeConn(dsn)
        with lock:
            created_conns.append(conn)
        return conn

    pool = PgConnectionPool("postgresql://user:pw@host:5432/db", max_size=4, connect_fn=connect_fn)

    def worker(idx):
        schema = f"folio_newsroom_room{idx % 4}"
        with pool.connection(schema) as conn:
            conn.execute("SELECT 1")
            time.sleep(0.01)

    with ThreadPoolExecutor(max_workers=16) as ex:
        list(ex.map(worker, range(24)))

    stats = pool.stats()
    assert len(created_conns) <= 4
    assert stats["created"] <= 4
    assert stats["active"] == 0
    assert stats["totalCheckouts"] == 24
    assert stats["totalConnects"] <= 4
    # Connections switched search_path safely
    all_sql = [sql for c in created_conns for sql, _ in c.queries]
    assert any('SET search_path TO "folio_newsroom_room0"' in s for s in all_sql)
    pool.close()
    assert all(c.closed for c in created_conns)


def test_pg_pool_prefers_idle_connection_with_matching_search_path():
    created = []

    def connect_fn(dsn, connect_timeout=5.0):
        c = _FakeConn(dsn)
        created.append(c)
        return c

    pool = PgConnectionPool("postgresql://u:p@h:5432/db", max_size=4, connect_fn=connect_fn)
    # Warm two connections concurrently: one on public (None), one on newsroom_a
    with pool.connection(None):
        with pool.connection("folio_newsroom_a"):
            pass
    assert len(created) == 2
    initial_switches = sum(1 for c in created for sql, _ in c.queries if "SET search_path" in sql)

    # Alternate public and newsroom_a repeatedly: schema affinity should avoid extra SET search_path calls
    for _ in range(6):
        with pool.connection(None):
            pass
        with pool.connection("folio_newsroom_a"):
            pass

    after_switches = sum(1 for c in created for sql, _ in c.queries if "SET search_path" in sql)
    assert after_switches == initial_switches
    pool.close()


def test_pg_pool_rolls_back_and_evicts_broken_connections():
    conns = []

    def connect_fn(dsn, connect_timeout=5.0):
        c = _FakeConn(dsn)
        conns.append(c)
        return c

    pool = PgConnectionPool("postgresql://u:p@h:5432/db", max_size=2, connect_fn=connect_fn)
    with pytest.raises(ValueError):
        with pool.connection("folio_newsroom_x") as conn:
            conn.execute("INSERT INTO t VALUES (1)")
            raise ValueError("app error")
    # Connection rolled back and stayed reusable
    assert conns[0].rollbacks == 1
    assert not conns[0].closed
    assert pool.stats()["idle"] == 1

    # Now mark connection broken -> must be evicted on checkin
    with pool.connection("folio_newsroom_x") as conn:
        conn.broken = True
    assert conns[0].closed is True
    assert pool.stats()["created"] == 0
    pool.close()


def test_pgvector_store_resolves_supabase_extensions_schema_and_caches_l1(monkeypatch):
    close_all_pools()
    clear_pgvector_store_cache()
    created = []

    def fake_connect(dsn, connect_timeout=5.0):
        c = _FakeConn(dsn)
        created.append(c)
        return c

    store = PgVectorStore("postgresql://u:p@h:5432/db", connect_fn=fake_connect)
    assert store._vector_type == '"extensions".vector'
    assert store._cosine_op == 'OPERATOR("extensions".<=>)'
    # Verify search SQL qualifies the <=> operator so custom newsroom search_paths never hit UndefinedFunction
    store.search("upstage:solar-embedding-2", [1.0, 0.0, 0.0], top_k=3, candidate_chunk_ids={"c1"})
    search_sqls = [q for c in created for (q, _) in c.queries if "chunk_pgvectors" in q and "similarity" in q]
    assert search_sqls and all('OPERATOR("extensions".<=>)' in q for q in search_sqls)
    # First get_embeddings hits DB, second hits L1 cache with zero extra connections
    before = len(created)
    res1 = store.get_embeddings("upstage:solar-embedding-2", {"c1"})
    assert res1 == {"c1": [1.0, 0.0, 0.0]}
    assert len(created) == before + 1

    res2 = store.get_embeddings("upstage:solar-embedding-2", {"c1"})
    assert res2 == {"c1": [1.0, 0.0, 0.0]}
    assert len(created) == before + 1  # Zero DB round-trips!

    # create_vector_store caches PgVectorStore per DSN so _init_schema runs only once
    monkeypatch.setattr("backend.storage.pg_pool.PgConnectionPool._open_new", lambda self: _pooled_fake(self, created))
    s1 = create_vector_store("postgresql://u:p@h:5432/db?options=-c%20search_path%3Dfolio_newsroom_a")
    s2 = create_vector_store("postgresql://u:p@h:5432/db?options=-c%20search_path%3Dfolio_newsroom_a")
    assert s1 is s2
    metrics = pg_pool_metrics()
    assert metrics["poolCount"] == 1
    clear_pgvector_store_cache()
    close_all_pools()


def _pooled_fake(pool, created):
    from backend.storage.pg_pool import _PooledEntry

    c = _FakeConn(pool.base_dsn)
    created.append(c)
    pool._total_connects += 1
    return _PooledEntry(c)


def test_upstage_embedding_provider_caches_queries_and_passages_and_skips_f2llm(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        calls.append(body)
        data = [
            {"index": i, "embedding": [1.0, float(i), 0.5]}
            for i in range(len(body["input"]))
        ]
        return httpx.Response(200, json={"model": body["model"], "data": data})

    provider = UpstageEmbeddingProvider(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )
    try:
        # Query cache hit (normalizes whitespace)
        v1 = provider.embed_query("  cách pha   trà xanh  ")
        v2 = provider.embed_query("cách pha trà xanh")
        assert v1 == v2
        assert len(calls) == 1
        assert calls[0]["model"] == "solar-embedding-2-query"

        # Passage cache hit + intra-batch deduplication
        p1 = provider.embed_passages(["Đoạn A", "Đoạn B", "Đoạn A"])
        assert len(p1) == 3 and p1[0] == p1[2]
        assert len(calls) == 2
        assert calls[1]["model"] == "solar-embedding-2-passage"
        assert calls[1]["input"] == ["Đoạn A", "Đoạn B"]

        # Second call with one cached + one new chunk only fetches the new chunk
        p2 = provider.embed_passages(["Đoạn B", "Đoạn C"])
        assert len(calls) == 3
        assert calls[2]["input"] == ["Đoạn C"]
        assert p2[0] == p1[1]

        stats = provider.cache_stats()
        assert stats["hits"] >= 2
        assert stats["queryEntries"] == 1
        assert stats["passageEntries"] == 3
    finally:
        provider.close()

    # Factory with EMBEDDING_PROVIDER=upstage never imports/initializes F2LLM and reuses singleton
    _UPSTAGE_PROVIDERS.clear()
    monkeypatch.setenv("EMBEDDING_PROVIDER", "upstage")
    monkeypatch.setenv("UPSTAGE_API_KEY", "test-key-factory")

    def forbidden_local(*args, **kwargs):
        raise AssertionError("F2LLM must NEVER be initialized when EMBEDDING_PROVIDER=upstage!")

    monkeypatch.setattr("backend.domains.knowledge.retrieval.provider._local_provider", forbidden_local)
    f1 = EmbeddingProviderFactory.create()
    f2 = EmbeddingProviderFactory.create()
    assert f1 is f2
    assert f1.provider_name == "upstage"
    assert f1.model_id == "upstage:solar-embedding-2"
    _UPSTAGE_PROVIDERS.clear()
