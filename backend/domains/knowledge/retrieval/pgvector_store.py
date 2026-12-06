"""PostgreSQL pgvector-backed VectorStore implementation."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple

from backend.domains.knowledge.retrieval.provider import l2_normalize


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
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[Any]:
        if self._connect_fn is not None:
            conn = self._connect_fn(self.dsn)
        else:
            import psycopg
            conn = psycopg.connect(self.dsn)
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chunk_pgvectors (
                    chunk_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    embedding vector NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (chunk_id, model_id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_chunk_pgvectors_model ON chunk_pgvectors(model_id)"
            )
            conn.commit()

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
        for chunk_id, vec in items:
            if len(vec) != first_dim:
                raise ValueError(
                    f"Dimension mismatch in batch: expected {first_dim}, got {len(vec)} for {chunk_id}"
                )
            norm_vec = l2_normalize(vec)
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
                        """
                        INSERT INTO chunk_pgvectors (chunk_id, model_id, dim, embedding)
                        VALUES (%s, %s, %s, %s::vector)
                        ON CONFLICT (chunk_id, model_id) DO UPDATE SET
                            dim = EXCLUDED.dim,
                            embedding = EXCLUDED.embedding,
                            created_at = NOW()
                        """,
                        rows,
                    )
                conn.commit()

        return len(rows)

    def get_embeddings(self, model_id, chunk_ids):
        if not chunk_ids:
            return {}
        with self._connect() as conn:
            rows = conn.execute('SELECT chunk_id, embedding::text FROM chunk_pgvectors WHERE model_id=%s AND chunk_id = ANY(%s)', (model_id, list(chunk_ids))).fetchall()
        import json
        return {cid: json.loads(vector) for cid, vector in rows}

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
                    """
                    SELECT chunk_id, 1 - (embedding <=> %s::vector) AS similarity
                    FROM chunk_pgvectors
                    WHERE model_id = %s AND chunk_id = ANY(%s)
                    ORDER BY embedding <=> %s::vector ASC, chunk_id ASC
                    LIMIT %s
                    """,
                    (q_literal, model_id, list(candidate_chunk_ids), q_literal, top_k),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT chunk_id, 1 - (embedding <=> %s::vector) AS similarity
                    FROM chunk_pgvectors
                    WHERE model_id = %s
                    ORDER BY embedding <=> %s::vector ASC, chunk_id ASC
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
