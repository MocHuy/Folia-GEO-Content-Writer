"""Unit tests for EmbeddingProvider, Mock, Upstage, and F2LLM adapters (N3.2)."""

import pytest
from backend.domains.knowledge.retrieval.provider import (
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


def test_local_provider_is_reused_and_warmed_without_loading_real_model(monkeypatch):
    from backend.domains.knowledge.retrieval import provider as module
    module._local_provider.cache_clear()
    monkeypatch.setenv('EMBEDDING_PROVIDER', 'f2llm')
    monkeypatch.setenv('F2LLM_MODEL', 'test-model-0.6B')
    monkeypatch.setenv('EMBEDDING_DEVICE', 'cpu')
    calls = []
    monkeypatch.setattr(module.F2LLMEmbeddingProvider, 'embed_query', lambda self, query: calls.append(self))
    try:
        module.warmup_local_embeddings()
        first = EmbeddingProviderFactory.create()
        second = EmbeddingProviderFactory.create()
        assert first is second is calls[0]
        from backend.domains.knowledge.checker_retrieval import checker_retriever
        a, b = checker_retriever(), checker_retriever()
        assert a.embedding_provider is b.embedding_provider is first
        assert a.vector_store is not b.vector_store
    finally:
        module._local_provider.cache_clear()


@pytest.mark.parametrize('device,cuda,expected', [('auto', False, 'cpu'), ('auto', True, 'cuda'), ('cpu', True, 'cpu')])
def test_f2llm_330m_resolves_device_before_loading(monkeypatch, device, cuda, expected):
    """No real torch, model download or environment access; reject literal 'auto'."""
    import sys
    from types import ModuleType, SimpleNamespace
    from backend.domains.knowledge.retrieval.download_f2llm import F2LLM330MEmbeddingProvider
    torch = ModuleType('torch')
    torch.cuda = SimpleNamespace(is_available=lambda: cuda, is_bf16_supported=lambda: False)
    torch.float32, torch.bfloat16 = 'float32', 'bfloat16'
    nn, functional = ModuleType('torch.nn'), ModuleType('torch.nn.functional')
    torch.nn, nn.functional = nn, functional
    devices = []
    class Model:
        def to(self, target):
            assert target in ('cpu', 'cuda')
            devices.append(target)
            return self
        def eval(self): pass
    transformers = ModuleType('transformers')
    transformers.AutoTokenizer = SimpleNamespace(from_pretrained=lambda *a, **kw: object())
    transformers.AutoModel = SimpleNamespace(from_pretrained=lambda *a, **kw: Model())
    for name, module in [('torch', torch), ('torch.nn', nn), ('torch.nn.functional', functional), ('transformers', transformers)]:
        monkeypatch.setitem(sys.modules, name, module)
    provider = F2LLM330MEmbeddingProvider(device=device)
    provider._ensure_model()
    assert provider.device == expected and devices == [expected]

