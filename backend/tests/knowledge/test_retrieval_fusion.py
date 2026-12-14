"""Unit tests for Reciprocal Rank Fusion (RRF) (N3.2)."""

import pytest
from backend.domains.knowledge.retrieval.bm25 import BM25Match
from backend.domains.knowledge.retrieval.fusion import reciprocal_rank_fusion


def test_rrf_prioritizes_items_matching_both_lexical_and_vector():
    # c1 is rank 1 in both BM25 and Vector
    # c2 is rank 2 in BM25, not present in Vector
    # c3 is rank 1 in Vector, not present in BM25
    bm25_matches = [
        BM25Match(chunk_id="c1", score=5.0, rank=1, matched_terms=2),
        BM25Match(chunk_id="c2", score=4.0, rank=2, matched_terms=1),
    ]
    vector_matches = [
        ("c1", 0.95, 1),
        ("c3", 0.90, 2),
    ]

    fused = reciprocal_rank_fusion(bm25_matches, vector_matches, k=60, top_k=3)
    assert len(fused) == 3

    # c1 must be rank 1 with score = 1/(60+1) + 1/(60+1) = 2/61 ≈ 0.03278
    top = fused[0]
    assert top.chunk_id == "c1"
    assert top.rank == 1
    assert pytest.approx(top.rrf_score, abs=1e-5) == (1 / 61.0 + 1 / 61.0)
    assert top.bm25_rank == 1
    assert top.vector_rank == 1


def test_rrf_empty_inputs_returns_empty():
    assert reciprocal_rank_fusion([], []) == []


def test_rrf_weighting_affects_ranking():
    # c_bm25 is rank 1 in BM25, c_vec is rank 1 in Vector
    bm25_matches = [BM25Match(chunk_id="c_bm25", score=10.0, rank=1, matched_terms=3)]
    vector_matches = [("c_vec", 0.99, 1)]

    # If vector weight is higher (2.0 vs 1.0), c_vec must rank first
    fused = reciprocal_rank_fusion(
        bm25_matches,
        vector_matches,
        k=60,
        bm25_weight=1.0,
        vector_weight=2.0,
        top_k=2,
    )
    assert fused[0].chunk_id == "c_vec"
    assert fused[1].chunk_id == "c_bm25"

