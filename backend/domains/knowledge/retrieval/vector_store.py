"""VectorStore interface and SQLite BLOB implementation with NumPy cosine similarity."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional, Protocol, Sequence, Set, Tuple

import numpy as np

from backend.domains.knowledge.retrieval.provider import l2_normalize


class VectorStore(Protocol):
    """Abstract interface for dense vector persistence and search."""

    def get_embeddings(self, model_id: str, chunk_ids: Set[str]) -> Dict[str, List[float]]:
        """Read exact-content cached vectors in one embedding space."""
        ...

    def save_embeddings(
        self,
        model_id: str,
        items: Sequence[Tuple[str, List[float]]],  # (chunk_id, vector)
    ) -> int:
        """Batch-insert or replace chunk embeddings inside a transaction."""
        ...

    def search(
        self,
        model_id: str,
        query_vector: List[float],
        top_k: int = 20,
        candidate_chunk_ids: Optional[Set[str]] = None,
    ) -> List[Tuple[str, float, int]]:  # (chunk_id, similarity, rank)
        """Find the nearest vectors using cosine similarity (dot product on L2-normalized vectors)."""
        ...

    def delete_by_chunk_ids(self, chunk_ids: Sequence[str], model_id: Optional[str] = None) -> int:
        """Delete embeddings for specified chunks."""
        ...

    def get_stats(self, model_id: Optional[str] = None) -> Dict[str, Any]:
        """Return counts, dimensions, and indexed models."""
        ...


class SQLiteBlobVectorStore:
    """SQLite-backed vector store using BLOB storage and NumPy vectorized dot product.

    Uses compound primary key (chunk_id, model_id) to strictly isolate different
    embedding spaces (e.g. Upstage vs F2LLM vs Mock).
    All vectors are L2-normalized prior to serialization as float32 bytes.
    """

    def __init__(self, db_path_or_store: Any) -> None:
        self.lock = threading.RLock()
        if isinstance(db_path_or_store, str):
            self.db_path = db_path_or_store
            self._external_store = None
        elif hasattr(db_path_or_store, "connect"):
            self.db_path = None
            self._external_store = db_path_or_store
        else:
            self.db_path = str(db_path_or_store)
            self._external_store = None

        if self.db_path and self.db_path != ":memory:":
            import os
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)

        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        if self._external_store:
            with self._external_store.connect() as conn:
                yield conn
        else:
            conn = sqlite3.connect(self.db_path, timeout=10)
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=10000")
            try:
                yield conn
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS chunk_embeddings (
                    chunk_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    dim INTEGER NOT NULL,
                    embedding BLOB NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (chunk_id, model_id)
                );
                CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_model ON chunk_embeddings(model_id);
            """)

    def save_embeddings(
        self,
        model_id: str,
        items: Sequence[Tuple[str, List[float]]],
    ) -> int:
        """Save a batch of embeddings atomically.

        Validates dimension consistency, normalizes to L2, and inserts within a transaction.
        """
        if not items:
            return 0

        first_dim = len(items[0][1])
        if first_dim == 0:
            raise ValueError("Vector dimension cannot be zero.")

        # Prepare normalized binary rows and validate all match the batch dimension
        rows = []
        for chunk_id, vec in items:
            if len(vec) != first_dim:
                raise ValueError(
                    f"Dimension mismatch in batch: expected {first_dim}, got {len(vec)} for {chunk_id}"
                )
            # Guarantee L2-normalized float32 representation
            norm_vec = l2_normalize(vec)
            blob = np.array(norm_vec, dtype=np.float32).tobytes()
            rows.append((chunk_id, model_id, first_dim, blob))

        with self.lock:
            with self._connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                # Verify existing dimension for this model_id if already present
                existing = conn.execute(
                    "SELECT dim FROM chunk_embeddings WHERE model_id = ? LIMIT 1",
                    (model_id,),
                ).fetchone()
                if existing and existing[0] != first_dim:
                    raise ValueError(
                        f"Model '{model_id}' dimension mismatch: database has {existing[0]}, input has {first_dim}"
                    )

                conn.executemany(
                    """
                    INSERT INTO chunk_embeddings (chunk_id, model_id, dim, embedding)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(chunk_id, model_id) DO UPDATE SET
                        dim = excluded.dim,
                        embedding = excluded.embedding,
                        created_at = CURRENT_TIMESTAMP
                    """,
                    rows,
                )
                conn.commit()

        return len(rows)

    def get_embeddings(self, model_id, chunk_ids):
        result = {}
        with self._connect() as conn:
            ids = list(chunk_ids)
            for offset in range(0, len(ids), 900):
                batch = ids[offset:offset + 900]
                rows = conn.execute('SELECT chunk_id, embedding FROM chunk_embeddings WHERE model_id=? AND chunk_id IN (' + ','.join('?' for _ in batch) + ')', [model_id, *batch]).fetchall()
                result.update({cid: np.frombuffer(blob, dtype=np.float32).tolist() for cid, blob in rows})
        return result

    def search(
        self,
        model_id: str,
        query_vector: List[float],
        top_k: int = 20,
        candidate_chunk_ids: Optional[Set[str]] = None,
    ) -> List[Tuple[str, float, int]]:
        """Compute cosine similarity against all candidates matching model_id.

        Uses NumPy matrix multiplication for vectorized dot product on L2-normalized floats.
        Returns list of (chunk_id, similarity_score, rank).
        """
        if not query_vector:
            return []

        q_norm = np.array(l2_normalize(query_vector), dtype=np.float32)
        q_dim = len(q_norm)

        with self._connect() as conn:
            if candidate_chunk_ids is not None:
                if not candidate_chunk_ids:
                    return []
                # Fetch only candidate chunk IDs within this model space
                c_list = list(candidate_chunk_ids)
                # Chunk SQL IN clause if list is very large
                rows = []
                for i in range(0, len(c_list), 900):
                    batch_c = c_list[i : i + 900]
                    placeholders = ",".join("?" for _ in batch_c)
                    query_sql = f"""
                        SELECT chunk_id, dim, embedding
                        FROM chunk_embeddings
                        WHERE model_id = ? AND chunk_id IN ({placeholders})
                    """
                    batch_rows = conn.execute(query_sql, [model_id] + batch_c).fetchall()
                    rows.extend(batch_rows)
            else:
                rows = conn.execute(
                    "SELECT chunk_id, dim, embedding FROM chunk_embeddings WHERE model_id = ?",
                    (model_id,),
                ).fetchall()

        if not rows:
            return []

        # Validate dimension compatibility
        first_row_dim = rows[0][1]
        if first_row_dim != q_dim:
            raise ValueError(
                f"Query vector dimension {q_dim} does not match model '{model_id}' dimension {first_row_dim}"
            )

        chunk_ids = [r[0] for r in rows]
        # Stack all blobs into a 2D float32 matrix: shape (N, dim)
        blobs = b"".join(r[2] for r in rows)
        matrix = np.frombuffer(blobs, dtype=np.float32).reshape(len(rows), q_dim)

        # Dot product against query vector gives cosine similarity directly
        similarities = np.dot(matrix, q_norm)

        # Top-k selection
        n_candidates = len(chunk_ids)
        k = min(top_k, n_candidates)
        if k == 0:
            return []

        # Use argpartition for fast top-k then sort those top-k items
        if k < n_candidates:
            top_indices = np.argpartition(-similarities, k)[:k]
            top_sorted = top_indices[np.argsort(-similarities[top_indices])]
        else:
            top_sorted = np.argsort(-similarities)

        results: List[Tuple[str, float, int]] = []
        for rank, idx in enumerate(top_sorted, start=1):
            results.append((chunk_ids[idx], float(similarities[idx]), rank))

        return results

    def delete_by_chunk_ids(self, chunk_ids: Sequence[str], model_id: Optional[str] = None) -> int:
        if not chunk_ids:
            return 0
        c_list = list(chunk_ids)
        deleted = 0
        with self.lock:
            with self._connect() as conn:
                for i in range(0, len(c_list), 900):
                    batch_c = c_list[i : i + 900]
                    placeholders = ",".join("?" for _ in batch_c)
                    if model_id:
                        query_sql = f"DELETE FROM chunk_embeddings WHERE model_id = ? AND chunk_id IN ({placeholders})"
                        cur = conn.execute(query_sql, [model_id] + batch_c)
                    else:
                        query_sql = f"DELETE FROM chunk_embeddings WHERE chunk_id IN ({placeholders})"
                        cur = conn.execute(query_sql, batch_c)
                    deleted += cur.rowcount
                conn.commit()
        return deleted

    def get_stats(self, model_id: Optional[str] = None) -> Dict[str, Any]:
        with self._connect() as conn:
            if model_id:
                row = conn.execute(
                    "SELECT COUNT(*), dim FROM chunk_embeddings WHERE model_id = ? GROUP BY dim",
                    (model_id,),
                ).fetchone()
                return {
                    "model_id": model_id,
                    "count": row[0] if row else 0,
                    "dimension": row[1] if row else None,
                }
            rows = conn.execute(
                "SELECT model_id, dim, COUNT(*) FROM chunk_embeddings GROUP BY model_id, dim"
            ).fetchall()
            return {
                "models": [
                    {"model_id": r[0], "dimension": r[1], "count": r[2]}
                    for r in rows
                ]
            }


class MemoryVectorStore:
    """Private transient index for unbound/offline callers; never touches a global DB."""
    def __init__(self):
        self.vectors = {}

    def save_embeddings(self, model_id, items):
        self.vectors.update({(model_id, cid): l2_normalize(vec) for cid, vec in items})
        return len(items)

    def get_embeddings(self, model_id, chunk_ids):
        return {cid: self.vectors[(model_id, cid)] for cid in chunk_ids if (model_id, cid) in self.vectors}

    def search(self, model_id, query_vector, top_k=20, candidate_chunk_ids=None):
        query = l2_normalize(query_vector)
        matches = [(cid, float(np.dot(query, vec))) for (mid, cid), vec in self.vectors.items()
                   if mid == model_id and (candidate_chunk_ids is None or cid in candidate_chunk_ids)]
        matches.sort(key=lambda item: (-item[1], item[0]))
        return [(cid, score, rank) for rank, (cid, score) in enumerate(matches[:top_k], 1)]

    def delete_by_chunk_ids(self, chunk_ids, model_id=None):
        keys = [k for k in self.vectors if k[1] in chunk_ids and (model_id is None or k[0] == model_id)]
        for key in keys:
            del self.vectors[key]
        return len(keys)

    def get_stats(self, model_id=None):
        return {'count': sum(mid == model_id for mid, _ in self.vectors)}


_PGVECTOR_STORE_LOCK = threading.Lock()
_PGVECTOR_STORES: Dict[str, VectorStore] = {}


def clear_pgvector_store_cache() -> None:
    with _PGVECTOR_STORE_LOCK:
        _PGVECTOR_STORES.clear()


def create_vector_store(db_path_or_store: Any = None) -> VectorStore:
    """Return a cached PgVectorStore for PostgreSQL DSNs, otherwise SQLiteBlobVectorStore."""
    if db_path_or_store is None:
        return MemoryVectorStore()
    if getattr(db_path_or_store, 'managed_schema', False):
        db_path_or_store = db_path_or_store.dsn
    if isinstance(db_path_or_store, str) and db_path_or_store.strip().startswith(("postgresql://", "postgres://")):
        dsn = db_path_or_store.strip()
        with _PGVECTOR_STORE_LOCK:
            cached = _PGVECTOR_STORES.get(dsn)
            if cached is not None:
                return cached
        from backend.domains.knowledge.retrieval.pgvector_store import PgVectorStore
        store = PgVectorStore(dsn)
        with _PGVECTOR_STORE_LOCK:
            if len(_PGVECTOR_STORES) >= 32:
                _PGVECTOR_STORES.pop(next(iter(_PGVECTOR_STORES)))
            _PGVECTOR_STORES[dsn] = store
        return store
    return SQLiteBlobVectorStore(db_path_or_store)
