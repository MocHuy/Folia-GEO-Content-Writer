"""Unit tests for SQLiteBlobVectorStore (N3.2)."""

import pytest
import numpy as np
from backend.domains.knowledge.retrieval.vector_store import SQLiteBlobVectorStore
from backend.domains.knowledge.retrieval.provider import l2_normalize


def test_sqlite_vector_store_compound_key_and_search(tmp_path):
    db_file = tmp_path / "test_vec.sqlite3"
    store = SQLiteBlobVectorStore(str(db_file))

    model_a = "upstage:solar-embedding-2"
    model_b = "codefuse:f2llm-v2-0.6b"

    # Vectors for Model A (dim = 3)
    # c1: along x-axis, c2: along y-axis, c3: along z-axis
    v1 = [1.0, 0.0, 0.0]
    v2 = [0.0, 1.0, 0.0]
    v3 = [0.0, 0.0, 1.0]

    count_a = store.save_embeddings(model_a, [("c1", v1), ("c2", v2), ("c3", v3)])
    assert count_a == 3

    # Same chunk_id "c1" saved under Model B with completely different values
    count_b = store.save_embeddings(model_b, [("c1", [0.0, 1.0, 0.0])])
    assert count_b == 1

    # Search in Model A with query aligned with c1 [1, 0, 0]
    matches_a = store.search(model_a, [1.0, 0.0, 0.0], top_k=2)
    assert len(matches_a) == 2
    top_id, top_sim, top_rank = matches_a[0]
    assert top_id == "c1"
    assert top_rank == 1
    assert pytest.approx(top_sim, abs=1e-5) == 1.0

    # Orthogonal vector c2 must have cosine similarity ~ 0.0
    second_id, second_sim, second_rank = matches_a[1]
    assert pytest.approx(second_sim, abs=1e-5) == 0.0

    # Search in Model B must use Model B's vector for c1
    # Under Model B, c1 is [0, 1, 0], so searching [1, 0, 0] will give sim = 0.0
    matches_b = store.search(model_b, [1.0, 0.0, 0.0], top_k=1)
    assert len(matches_b) == 1
    assert matches_b[0][0] == "c1"
    assert pytest.approx(matches_b[0][1], abs=1e-5) == 0.0


def test_dimension_mismatch_raises_error(tmp_path):
    store = SQLiteBlobVectorStore(str(tmp_path / "dim_err.sqlite3"))
    model = "test:model"

    # Save 3-dim vector
    store.save_embeddings(model, [("c1", [1.0, 0.0, 0.0])])

    # Attempt to save 4-dim vector for same model
    with pytest.raises(ValueError, match="dimension mismatch"):
        store.save_embeddings(model, [("c2", [1.0, 0.0, 0.0, 0.0])])

    # Attempt to query with 4-dim vector against 3-dim model
    with pytest.raises(ValueError, match="Query vector dimension"):
        store.search(model, [1.0, 0.0, 0.0, 0.0])


def test_transaction_rollback_on_batch_error(tmp_path):
    store = SQLiteBlobVectorStore(str(tmp_path / "rollback.sqlite3"))
    model = "test:tx"

    # Batch where one item has inconsistent dimension
    invalid_batch = [
        ("c1", [1.0, 0.0, 0.0]),
        ("c2", [0.0, 1.0]),  # Wrong dim
    ]
    with pytest.raises(ValueError):
        store.save_embeddings(model, invalid_batch)

    # Nothing should have been inserted
    stats = store.get_stats(model)
    assert stats["count"] == 0

