"""Unit tests for EmbeddingProvider, Mock, Upstage, and F2LLM adapters (N3.2)."""

import pytest
from backend.retrieval.provider import (
    EmbeddingProvider,
    EmbeddingProviderFactory,
    F2LLMEmbeddingProvider,
    MockEmbeddingProvider,
    UpstageEmbeddingProvider,
    l2_normalize,
)


def test_mock_provider_is_deterministic_and_l2_normalized():
    provider = MockEmbeddingProvider(dimension=512)
    assert provider.provider_name == "mock"
    assert provider.dimension == 512

    v1 = provider.embed_query("trà thảo mộc hoa cúc")
    v2 = provider.embed_query("trà thảo mộc hoa cúc")

    # Identical query produces identical vector
    assert v1 == v2
    assert len(v1) == 512

    # L2 norm must be approximately 1.0
    norm = sum(x * x for x in v1) ** 0.5
    assert pytest.approx(norm, abs=1e-5) == 1.0


def test_f2llm_adapter_query_instruction_formatting():
    # Verify instruction according to model card
    adapter = F2LLMEmbeddingProvider()
    assert adapter.provider_name == "f2llm"
    assert adapter.model_id == "codefuse:f2llm-v2-0.6b"
    assert adapter.dimension == 1024
    assert "Instruct: Given a question, retrieve passages" in adapter.QUERY_INSTRUCTION


def test_upstage_provider_model_separation():
    provider = UpstageEmbeddingProvider(
        api_key="test-key",
        space_id="upstage:solar-embedding-2",
        passage_model="solar-embedding-2-passage",
        query_model="solar-embedding-2-query",
    )
    assert provider.model_id == "upstage:solar-embedding-2"
    assert provider.passage_model == "solar-embedding-2-passage"
    assert provider.query_model == "solar-embedding-2-query"


def test_provider_factory_fallback_to_mock_when_no_key(monkeypatch):
    monkeypatch.delenv("UPSTAGE_API_KEY", raising=False)
    monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)

    provider = EmbeddingProviderFactory.create()
    assert provider.provider_name == "mock"
    assert provider.dimension == 1024

