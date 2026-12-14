"""Unit tests for pure Python BM25 indexer and scoring (N3.2)."""

import pytest
from backend.domains.knowledge.retrieval.bm25 import BM25Index


def test_bm25_indexes_and_ranks_relevant_chunks():
    chunks = [
        {"id": "c1", "quote": "Cúc Mộc gồm hoa cúc sấy, túi 40 g, giá 85.000 đồng.", "metadata": {"title": "Danh mục"}},
        {"id": "c2", "quote": "Gừng Sả gồm gừng và sả sấy, vị ấm, giá 78.000 đồng.", "metadata": {"title": "Danh mục"}},
        {"id": "c3", "quote": "Trước khi pha trà, cần làm sạch và tráng ấm bằng nước nóng.", "metadata": {"title": "Hướng dẫn"}},
    ]

    index = BM25Index()
    index.index_chunks(chunks)
    assert index.doc_count == 3

    # Query for Cúc Mộc should rank c1 first
    matches = index.search("hoa cúc sấy Cúc Mộc", top_k=3)
    assert len(matches) > 0
    assert matches[0].chunk_id == "c1"
    assert matches[0].rank == 1
    assert matches[0].score > 0

    # Query for tráng ấm should rank c3 first
    matches_tea = index.search("làm sạch và tráng ấm pha trà", top_k=3)
    assert len(matches_tea) > 0
    assert matches_tea[0].chunk_id == "c3"


def test_bm25_candidate_scoping():
    chunks = [
        {"id": "c1", "quote": "Trà thảo mộc bảo quản nơi khô ráo.", "metadata": {}},
        {"id": "c2", "quote": "Trà thảo mộc đóng kín túi sau khi mở.", "metadata": {}},
    ]
    index = BM25Index()
    index.index_chunks(chunks)

    # Restrict to only c2
    matches = index.search("trà thảo mộc", candidate_chunk_ids={"c2"})
    assert len(matches) == 1
    assert matches[0].chunk_id == "c2"


def test_bm25_no_match_returns_empty():
    chunks = [
        {"id": "c1", "quote": "Hoa cúc sấy và mật ong rừng.", "metadata": {}},
    ]
    index = BM25Index()
    index.index_chunks(chunks)

    matches = index.search("cà phê robusta buôn ma thuột")
    assert matches == []

