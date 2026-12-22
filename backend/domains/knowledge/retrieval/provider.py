"""Embedding provider protocols, Upstage client, F2LLM adapter, and deterministic mock."""

from __future__ import annotations

from collections import OrderedDict
import hashlib
import math
import os
import threading
import time
from functools import lru_cache
from typing import Any, Dict, List, Optional, Protocol, Tuple, runtime_checkable
from urllib.parse import urlparse

import httpx

from backend.contracts.llm_contracts import ProviderError


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Abstract protocol for text embedding providers."""

    @property
    def provider_name(self) -> str:
        """Name of provider engine: 'mock' | 'upstage' | 'f2llm'."""
        ...

    @property
    def model_id(self) -> str:
        """Stable embedding space identifier, e.g. 'upstage:solar-embedding-2'."""
        ...

    @property
    def dimension(self) -> int:
        """Embedding vector dimension."""
        ...

    def embed_query(self, query: str) -> List[float]:
        """Embed a search query with task instruction if required by the model."""
        ...

    def embed_passages(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        """Embed a batch of document/passage chunks."""
        ...


def l2_normalize(vector: List[float]) -> List[float]:
    """Normalize a vector to unit length (L2 norm = 1.0)."""
    norm = math.sqrt(sum(x * x for x in vector))
    if norm < 1e-12:
        return [0.0] * len(vector)
    return [x / norm for x in vector]


class MockEmbeddingProvider:
    """Deterministic, offline embedding provider for unit tests.

    Generates repeatable pseudo-vectors via SHA-256 token hashing.
    NOTE: Mock results are for unit and pipeline tests only; never use
    mock vectors to evaluate semantic retrieval quality.
    """

    def __init__(
        self,
        model_id: str = "mock:deterministic-1024",
        dimension: int = 1024,
    ) -> None:
        self._model_id = model_id
        self._dimension = dimension

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimension(self) -> int:
        return self._dimension

    def _hash_to_vector(self, text: str) -> List[float]:
        vec = [0.0] * self._dimension
        words = text.lower().split()
        if not words:
            return vec

        for word in words:
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            for i in range(0, min(len(digest), 16), 2):
                idx = (int.from_bytes(digest[i:i+2], "big")) % self._dimension
                val = (digest[i] - 128) / 128.0
                vec[idx] += val

        return l2_normalize(vec)

    def embed_query(self, query: str) -> List[float]:
        return self._hash_to_vector(query)

    def embed_passages(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        return [self._hash_to_vector(t) for t in texts]


class UpstageEmbeddingProvider:
    """Upstage Solar Embedding 2 client using official REST API.

    Uses solar-embedding-2-passage for chunks and solar-embedding-2-query for queries.
    Shared embedding space ID: 'upstage:solar-embedding-2'.
    """

    def __init__(
        self,
        api_key: str,
        space_id: str = "upstage:solar-embedding-2",
        passage_model: str = "solar-embedding-2-passage",
        query_model: str = "solar-embedding-2-query",
        base_url: str = "https://api.upstage.ai/v1",
        transport: Optional[httpx.BaseTransport] = None,
        timeout: float = 30.0,
        fallback_keys: Optional[Any] = None,
    ) -> None:
        from backend.llm.config import split_secret_keys

        self.api_keys = split_secret_keys(api_key, fallback_keys)
        if not self.api_keys:
            raise ValueError("Upstage API key is required.")
        u = urlparse(base_url)
        if u.scheme != "https" or u.hostname != "api.upstage.ai":
            raise ValueError(f"URL Upstage không hợp lệ: {base_url}")

        self.api_key = self.api_keys[0]
        self._key_cooldowns: Dict[str, float] = {}
        self._key_lock = threading.Lock()
        self._model_id = space_id
        self.passage_model = passage_model
        self.query_model = query_model
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.timeout = timeout
        self._dimension: int = 1024  # Default for solar-embedding-2; verified dynamically
        self._client = httpx.Client(
            transport=self.transport,
            timeout=self.timeout,
            limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
        )
        self._cache_lock = threading.Lock()
        self._query_cache: "OrderedDict[Tuple[str, str], Tuple[float, List[float]]]" = OrderedDict()
        self._passage_cache: "OrderedDict[Tuple[str, str], List[float]]" = OrderedDict()
        self._query_cache_max = 512
        self._query_cache_ttl = 1800.0
        self._passage_cache_max = 2048
        self._cache_hits = 0
        self._cache_misses = 0

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass

    def cache_stats(self) -> Dict[str, int]:
        with self._cache_lock:
            return {
                "queryEntries": len(self._query_cache),
                "passageEntries": len(self._passage_cache),
                "hits": self._cache_hits,
                "misses": self._cache_misses,
            }

    @property
    def provider_name(self) -> str:
        return "upstage"

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimension(self) -> int:
        return self._dimension

    def _ordered_keys(self) -> List[str]:
        now_mono = time.monotonic()
        with self._key_lock:
            active = [k for k in self.api_keys if self._key_cooldowns.get(k, 0.0) <= now_mono]
        return active or [self.api_keys[0]]

    def _cooldown_key(self, key: str, status: Optional[int] = None) -> None:
        if len(self.api_keys) <= 1:
            return
        ttl = 300.0 if status in (401, 402, 403) else 60.0
        with self._key_lock:
            self._key_cooldowns[key] = time.monotonic() + ttl

    def _call_api(self, model: str, input_texts: List[str]) -> List[List[float]]:
        url = f"{self.base_url}/embeddings"
        payload = {"model": model, "input": input_texts}
        keys = self._ordered_keys()
        last_error: Optional[ProviderError] = None

        for key_index, active_key in enumerate(keys):
            has_next_key = key_index + 1 < len(keys)
            headers = {
                "Authorization": f"Bearer {active_key}",
                "Content-Type": "application/json",
            }
            for attempt in range(3):
                try:
                    resp = self._client.post(url, headers=headers, json=payload)
                except httpx.TimeoutException:
                    last_error = ProviderError("timeout", "Upstage Embeddings phản hồi quá chậm.")
                    if has_next_key:
                        self._cooldown_key(active_key)
                        break
                    raise last_error from None
                except httpx.HTTPError:
                    last_error = ProviderError("connection", "Không kết nối được Upstage Embeddings.")
                    if has_next_key:
                        self._cooldown_key(active_key)
                        break
                    raise last_error from None

                if resp.status_code in (401, 402, 403) and has_next_key:
                    self._cooldown_key(active_key, resp.status_code)
                    last_error = ProviderError("provider_http", f"Upstage Embeddings HTTP {resp.status_code}", resp.status_code)
                    break

                if resp.status_code in (429, 502, 503, 504):
                    if has_next_key:
                        self._cooldown_key(active_key, resp.status_code)
                        last_error = ProviderError("provider_http", f"Upstage Embeddings HTTP {resp.status_code}", resp.status_code)
                        break
                    if attempt < 2:
                        time.sleep(2 ** attempt)
                        continue

                if resp.status_code != 200:
                    msg = f"Upstage Embeddings HTTP {resp.status_code}"
                    if resp.status_code == 401:
                        msg = "Khóa API Upstage không hợp lệ."
                    elif resp.status_code == 429:
                        msg = "Upstage đang giới hạn lượt gọi (Rate limit)."
                    raise ProviderError("provider_http", msg, resp.status_code)

                try:
                    data = resp.json()
                    raw_items = data.get("data", [])
                    raw_items.sort(key=lambda item: item.get("index", 0))
                    embeddings = [item["embedding"] for item in raw_items]
                    if embeddings:
                        self._dimension = len(embeddings[0])
                    return [l2_normalize(vec) for vec in embeddings]
                except (ValueError, KeyError, TypeError):
                    raise ProviderError("invalid_response", "Phản hồi Upstage Embeddings sai cấu trúc.")
            else:
                if has_next_key:
                    self._cooldown_key(active_key)
                    continue

        if last_error is not None:
            raise last_error
        raise ProviderError("retry_exhausted", "Hết lượt thử lại Upstage Embeddings.")

    def embed_query(self, query: str) -> List[float]:
        norm_q = " ".join(query.strip().split())
        if not norm_q:
            return [0.0] * self._dimension
        cache_key = (self.query_model, norm_q)
        now_ts = time.monotonic()
        with self._cache_lock:
            cached = self._query_cache.get(cache_key)
            if cached is not None and (now_ts - cached[0]) <= self._query_cache_ttl:
                self._query_cache.move_to_end(cache_key)
                self._cache_hits += 1
                return list(cached[1])
            if cached is not None:
                self._query_cache.pop(cache_key, None)
            self._cache_misses += 1
        results = self._call_api(self.query_model, [norm_q])
        vec = results[0] if results else [0.0] * self._dimension
        with self._cache_lock:
            self._query_cache[cache_key] = (time.monotonic(), list(vec))
            self._query_cache.move_to_end(cache_key)
            while len(self._query_cache) > self._query_cache_max:
                self._query_cache.popitem(last=False)
        return vec

    def embed_passages(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        if not texts:
            return []
        keys = [(self.passage_model, hashlib.sha256(t.encode("utf-8")).hexdigest()) for t in texts]
        resolved: Dict[int, List[float]] = {}
        missing_indices: List[int] = []
        with self._cache_lock:
            for idx, key in enumerate(keys):
                cached = self._passage_cache.get(key)
                if cached is not None:
                    self._passage_cache.move_to_end(key)
                    resolved[idx] = list(cached)
                    self._cache_hits += 1
                else:
                    missing_indices.append(idx)
                    self._cache_misses += 1
        if missing_indices:
            # Deduplicate identical missing passages within the same call.
            unique_by_key: "OrderedDict[Tuple[str, str], str]" = OrderedDict()
            for idx in missing_indices:
                unique_by_key.setdefault(keys[idx], texts[idx])
            unique_keys = list(unique_by_key.keys())
            unique_texts = list(unique_by_key.values())
            fetched: Dict[Tuple[str, str], List[float]] = {}
            for i in range(0, len(unique_texts), batch_size):
                batch_keys = unique_keys[i : i + batch_size]
                batch_texts = unique_texts[i : i + batch_size]
                batch_vectors = self._call_api(self.passage_model, batch_texts)
                for key, vec in zip(batch_keys, batch_vectors):
                    fetched[key] = vec
            with self._cache_lock:
                for key, vec in fetched.items():
                    self._passage_cache[key] = list(vec)
                    self._passage_cache.move_to_end(key)
                    while len(self._passage_cache) > self._passage_cache_max:
                        self._passage_cache.popitem(last=False)
            for idx in missing_indices:
                resolved[idx] = list(fetched[keys[idx]])
        return [resolved[i] for i in range(len(texts))]


class F2LLMEmbeddingProvider:
    """Adapter specification for codefuse-ai/F2LLM-v2-0.6B local embedding.

    Uses task instruction for query according to model card:
      'Instruct: Given a question, retrieve passages that can help answer the question.\\nQuery: {query}'
    Documents/passages are encoded as raw text without instruction prefix.
    Kept separate from core dependencies; requires sentence-transformers when invoked.
    """

    QUERY_INSTRUCTION = (
        "Instruct: Given a question, retrieve passages that can help answer the question.\nQuery: "
    )

    def __init__(
        self,
        model_name_or_path: str = "codefuse-ai/F2LLM-v2-0.6B",
        space_id: str = "codefuse:f2llm-v2-0.6b",
        device: Optional[str] = None,
        dimension: int = 1024,
    ) -> None:
        self.model_name_or_path = model_name_or_path
        self._model_id = space_id
        # Prefer CUDA when available.  CPU must be explicit (EMBEDDING_DEVICE=cpu).
        self.device = device or os.environ.get("EMBEDDING_DEVICE") or "auto"
        self._dimension = dimension
        self._model: Any = None

    @property
    def provider_name(self) -> str:
        return "f2llm"

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimension(self) -> int:
        return self._dimension

    def _ensure_model(self) -> Any:
        if self._model is None:
            try:
                import torch
                from sentence_transformers import SentenceTransformer
                if self.device == "auto":
                    self.device = "cuda" if torch.cuda.is_available() else "cpu"
                self._model = SentenceTransformer(self.model_name_or_path, device=self.device)
            except ImportError:
                raise ImportError(
                    "F2LLM yêu cầu 'sentence-transformers' trong môi trường benchmark. "
                    "Cài đặt riêng hoặc dùng Mock/Upstage cho môi trường chuẩn."
                )
        return self._model

    def embed_query(self, query: str) -> List[float]:
        model = self._ensure_model()
        formatted_query = f"{self.QUERY_INSTRUCTION}{query.strip()}"
        vector = model.encode(formatted_query, normalize_embeddings=True)
        return vector.tolist() if hasattr(vector, "tolist") else list(vector)

    def embed_passages(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        model = self._ensure_model()
        vectors = model.encode(texts, batch_size=batch_size, normalize_embeddings=True)
        return vectors.tolist() if hasattr(vectors, "tolist") else [list(v) for v in vectors]


@lru_cache(maxsize=4)
def _local_provider(model_name: str, device: str):
    """Reuse local model weights across retrievers; indexes remain isolated."""
    if "330m" in model_name.lower():
        from .download_f2llm import F2LLM330MEmbeddingProvider
        return F2LLM330MEmbeddingProvider(model_name_or_path=model_name, device=device)
    return F2LLMEmbeddingProvider(model_name_or_path=model_name, device=device)


def warmup_local_embeddings():
    if os.environ.get("EMBEDDING_PROVIDER", "").strip().lower() == "f2llm":
        provider = EmbeddingProviderFactory.create()
        provider.embed_query("Khởi tạo mô hình truy hồi")


_UPSTAGE_PROVIDER_LOCK = threading.Lock()
_UPSTAGE_PROVIDERS: Dict[Tuple[str, str, str, str, str], UpstageEmbeddingProvider] = {}


def _cached_upstage_provider(
    api_key: str,
    space_id: str,
    passage_model: str,
    query_model: str,
    base_url: str,
) -> UpstageEmbeddingProvider:
    key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
    cache_key = (key_hash, space_id, passage_model, query_model, base_url)
    with _UPSTAGE_PROVIDER_LOCK:
        existing = _UPSTAGE_PROVIDERS.get(cache_key)
        if existing is not None:
            return existing
        provider = UpstageEmbeddingProvider(
            api_key=api_key,
            space_id=space_id,
            passage_model=passage_model,
            query_model=query_model,
            base_url=base_url,
        )
        if len(_UPSTAGE_PROVIDERS) >= 8:
            old = _UPSTAGE_PROVIDERS.pop(next(iter(_UPSTAGE_PROVIDERS)))
            old.close()
        _UPSTAGE_PROVIDERS[cache_key] = provider
        return provider


def embedding_cache_stats() -> Dict[str, Any]:
    """Return aggregate cache telemetry across active Upstage embedding clients."""
    with _UPSTAGE_PROVIDER_LOCK:
        providers = list(_UPSTAGE_PROVIDERS.values())
    q_entries = 0
    p_entries = 0
    hits = 0
    misses = 0
    for provider in providers:
        st = provider.cache_stats()
        q_entries += st["queryEntries"]
        p_entries += st["passageEntries"]
        hits += st["hits"]
        misses += st["misses"]
    configured = os.environ.get("EMBEDDING_PROVIDER", "").strip().lower()
    if not configured:
        configured = "upstage" if os.environ.get("UPSTAGE_API_KEY", "").strip() else "mock"
    return {
        "provider": configured,
        "activeUpstageClients": len(providers),
        "queryEntries": q_entries,
        "passageEntries": p_entries,
        "hits": hits,
        "misses": misses,
    }


class EmbeddingProviderFactory:
    """Factory to create embedding providers from environment or explicit config."""

    @staticmethod
    def create(
        provider_type: Optional[str] = None,
        transport: Optional[httpx.BaseTransport] = None,
        **kwargs: Any,
    ) -> EmbeddingProvider:
        from backend.llm.config import split_secret_keys

        p_type = (provider_type or os.environ.get("EMBEDDING_PROVIDER") or "").lower().strip()
        upstage_keys = split_secret_keys(
            os.environ.get("UPSTAGE_API_KEY", ""),
            os.environ.get("UPSTAGE_API_KEY_FALLBACK", ""),
            os.environ.get("UPSTAGE_API_KEYS", ""),
        )

        if p_type == "f2llm":
            model_name = kwargs.get("model_name_or_path", os.environ.get("F2LLM_MODEL", "codefuse-ai/F2LLM-v2-330M"))
            device = kwargs.get("device") or os.environ.get("EMBEDDING_DEVICE") or "auto"
            return _local_provider(model_name, device)

        if p_type == "upstage" or (not p_type and upstage_keys):
            raw_kw_key = kwargs.get("api_key")
            raw_kw_fallback = kwargs.get("fallback_keys")
            resolved_keys = split_secret_keys(raw_kw_key, raw_kw_fallback) if raw_kw_key else upstage_keys
            if not resolved_keys:
                # Fallback to mock if API key absent
                return MockEmbeddingProvider()
            combined_key = ",".join(resolved_keys)
            space_id = kwargs.get("space_id", os.environ.get("UPSTAGE_EMBEDDING_SPACE", "upstage:solar-embedding-2"))
            passage_model = kwargs.get("passage_model", os.environ.get("UPSTAGE_PASSAGE_MODEL", "solar-embedding-2-passage"))
            query_model = kwargs.get("query_model", os.environ.get("UPSTAGE_QUERY_MODEL", "solar-embedding-2-query"))
            base_url = kwargs.get("base_url", os.environ.get("UPSTAGE_BASE_URL", "https://api.upstage.ai/v1"))
            if transport is None:
                return _cached_upstage_provider(combined_key, space_id, passage_model, query_model, base_url)
            return UpstageEmbeddingProvider(
                api_key=combined_key,
                space_id=space_id,
                passage_model=passage_model,
                query_model=query_model,
                base_url=base_url,
                transport=transport,
            )

        # Default fallback: deterministic mock for offline testability
        return MockEmbeddingProvider(
            model_id=kwargs.get("model_id", "mock:deterministic-1024"),
            dimension=kwargs.get("dimension", 1024),
        )
