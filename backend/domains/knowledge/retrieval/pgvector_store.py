"""PostgreSQL pgvector-backed VectorStore implementation."""

from __future__ import annotations

from collections import OrderedDict
import re
import threading
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple

from backend.domains.knowledge.retrieval.provider import l2_normalize

VECTOR_SCHEMA_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
L1_VECTOR_CACHE_MAX = 4096


def _format_vector(vec: Sequence[float]) -> str:
    return "[" + ",".join(f"{float(v):.8g}" for v in vec) + "]"


class PgVectorStore:
    """PostgreSQL vector store backed by the pgvector extension."""

    def __init__(self, dsn: str, *, connect_fn: Optional[Callable[[str], Any]] = None) -> None:
        self.dsn = dsn.strip()
        if not self.dsn:
            raise ValueError("PostgreSQL DSN cannot be empty.")
        self._connect_fn = connect_fn
        self.lock = threading.RLock()
        self._vector_schema: Optional[str] = None
        self._vector_type = "vector"
        self._cosine_op = "<=>"
        self._l1_cache: "OrderedDict[Tuple[str, str], List[float]]" = OrderedDict()
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[Any]:
        if self._connect_fn is not None:
            conn = self._connect_fn(self.dsn)
            try:
                yield conn
            finally:
                conn.close()
        else:
            from backend.storage.pg_pool import acquire_connection

            with acquire_connection(self.dsn, connect_timeout=5.0) as conn:
                yield conn

    def _resolve_vector_type(self, conn: Any) -> str:
        row = conn.execute(
            "SELECT n.nspname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vector' LIMIT 1"
        ).fetchone()
        if not row:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            row = conn.execute(
                "SELECT n.nspname FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace WHERE t.typname = 'vector' LIMIT 1"
            ).fetchone()
        if row and isinstance(row[0], str) and VECTOR_SCHEMA_RE.fullmatch(row[0]):
            self._vector_schema = row[0]
            self._cosine_op = f'OPERATOR("{row[0]}".<=>)'
            return f'"{row[0]}".vector'
        self._vector_schema = None
        self._cosine_op = "<=>"
        return "vector"

    def _init_schema(self) -> None:
        with self._connect() as conn:
            self._vector_type = self._resolve_vector_type(conn)
            conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS chunk_pgvectors (
                    chunk_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    embedding {self._vector_type} NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (chunk_id, model_id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_chunk_pgvectors_model ON chunk_pgvectors(model_id)"
            )
            conn.commit()

    def _cache_put(self, model_id: str, chunk_id: str, vec: List[float]) -> None:
        key = (model_id, chunk_id)
        if key in self._l1_cache:
            self._l1_cache.move_to_end(key)
        self._l1_cache[key] = vec
        while len(self._l1_cache) > L1_VECTOR_CACHE_MAX:
            self._l1_cache.popitem(last=False)

    def save_embeddings(
        self,
        model_id: str,
        items: Sequence[Tuple[str, List[float]]],
    ) -> int:
        if not items:
            return 0

        first_dim = len(items[0][1])
        if first_dim == 0:
            raise ValueError("Vector dimension cannot be zero.")

        rows = []
        normalized_items: List[Tuple[str, List[float]]] = []
        for chunk_id, vec in items:
            if len(vec) != first_dim:
                raise ValueError(
                    f"Dimension mismatch in batch: expected {first_dim}, got {len(vec)} for {chunk_id}"
                )
            norm_vec = l2_normalize(vec)
            normalized_items.append((chunk_id, norm_vec))
            rows.append((chunk_id, model_id, first_dim, _format_vector(norm_vec)))

        with self.lock:
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT dim FROM chunk_pgvectors WHERE model_id = %s LIMIT 1",
                    (model_id,),
                ).fetchone()
                if existing and existing[0] != first_dim:
                    raise ValueError(
                        f"Model '{model_id}' dimension mismatch: database has {existing[0]}, input has {first_dim}"
                    )

                with conn.cursor() as cur:
                    cur.executemany(
                        f"""
                        INSERT INTO chunk_pgvectors (chunk_id, model_id, dim, embedding)
                        VALUES (%s, %s, %s, %s::{self._vector_type})
                        ON CONFLICT (chunk_id, model_id) DO UPDATE SET
                            dim = EXCLUDED.dim,
                            embedding = EXCLUDED.embedding,
                            created_at = NOW()
                        """,
                        rows,
                    )
                conn.commit()
            for chunk_id, norm_vec in normalized_items:
                self._cache_put(model_id, chunk_id, norm_vec)

        return len(rows)

    def get_embeddings(self, model_id, chunk_ids):
        if not chunk_ids:
            return {}
        found: Dict[str, List[float]] = {}
        missing: List[str] = []
        with self.lock:
            for cid in chunk_ids:
                key = (model_id, cid)
                if key in self._l1_cache:
                    self._l1_cache.move_to_end(key)
                    found[cid] = self._l1_cache[key]
                else:
                    missing.append(cid)
        if not missing:
            return found
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT chunk_id, embedding::text FROM chunk_pgvectors WHERE model_id=%s AND chunk_id = ANY(%s)',
                (model_id, missing),
            ).fetchall()
        import json
        with self.lock:
            for cid, vector in rows:
                parsed = json.loads(vector)
                self._cache_put(model_id, cid, parsed)
                found[cid] = parsed
        return found

    def search(
        self,
        model_id: str,
        query_vector: List[float],
        top_k: int = 20,
        candidate_chunk_ids: Optional[Set[str]] = None,
    ) -> List[Tuple[str, float, int]]:
        if not query_vector or top_k <= 0:
            return []
        if candidate_chunk_ids is not None and not candidate_chunk_ids:
            return []

        q_norm = l2_normalize(query_vector)
        q_dim = len(q_norm)
        q_literal = _format_vector(q_norm)

        with self._connect() as conn:
            dim_row = conn.execute(
                "SELECT dim FROM chunk_pgvectors WHERE model_id = %s LIMIT 1",
                (model_id,),
            ).fetchone()
            if not dim_row:
                return []
            if dim_row[0] != q_dim:
                raise ValueError(
                    f"Query vector dimension {q_dim} does not match model '{model_id}' dimension {dim_row[0]}"
                )

            if candidate_chunk_ids is not None:
                rows = conn.execute(
                    f"""
                    SELECT chunk_id, 1 - (embedding {self._cosine_op} %s::{self._vector_type}) AS similarity
                    FROM chunk_pgvectors
                    WHERE model_id = %s AND chunk_id = ANY(%s)
                    ORDER BY embedding {self._cosine_op} %s::{self._vector_type} ASC, chunk_id ASC
                    LIMIT %s
                    """,
                    (q_literal, model_id, list(candidate_chunk_ids), q_literal, top_k),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"""
                    SELECT chunk_id, 1 - (embedding {self._cosine_op} %s::{self._vector_type}) AS similarity
                    FROM chunk_pgvectors
                    WHERE model_id = %s
                    ORDER BY embedding {self._cosine_op} %s::{self._vector_type} ASC, chunk_id ASC
                    LIMIT %s
                    """,
                    (q_literal, model_id, q_literal, top_k),
                ).fetchall()

        return [
            (row[0], float(row[1]), rank)
            for rank, row in enumerate(rows, start=1)
        ]

    def delete_by_chunk_ids(self, chunk_ids: Sequence[str], model_id: Optional[str] = None) -> int:
        if not chunk_ids:
            return 0
        c_list = list(chunk_ids)
        with self.lock:
            with self._connect() as conn:
                if model_id:
                    cur = conn.execute(
                        "DELETE FROM chunk_pgvectors WHERE model_id = %s AND chunk_id = ANY(%s)",
                        (model_id, c_list),
                    )
                else:
                    cur = conn.execute(
                        "DELETE FROM chunk_pgvectors WHERE chunk_id = ANY(%s)",
                        (c_list,),
                    )
                deleted = cur.rowcount or 0
                conn.commit()
            for cid in c_list:
                if model_id:
                    self._l1_cache.pop((model_id, cid), None)
                else:
                    for key in [k for k in self._l1_cache if k[1] == cid]:
                        self._l1_cache.pop(key, None)
        return deleted

    def get_stats(self, model_id: Optional[str] = None) -> Dict[str, Any]:
        with self._connect() as conn:
            if model_id:
                row = conn.execute(
                    "SELECT COUNT(*), dim FROM chunk_pgvectors WHERE model_id = %s GROUP BY dim",
                    (model_id,),
                ).fetchone()
                return {
                    "model_id": model_id,
                    "count": row[0] if row else 0,
                    "dimension": row[1] if row else None,
                }
            rows = conn.execute(
                "SELECT model_id, dim, COUNT(*) FROM chunk_pgvectors GROUP BY model_id, dim"
            ).fetchall()
            return {
                "models": [
                    {"model_id": r[0], "dimension": r[1], "count": r[2]}
                    for r in rows
                ]
            }
