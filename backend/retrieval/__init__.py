"""N3.2 Hybrid Retrieval Package: BM25, Dense Vector Search, RRF Fusion, and Scope Filtering."""

from .bm25 import BM25Index, BM25Match
from .fusion import FusedResult, reciprocal_rank_fusion
from .provider import (
    EmbeddingProvider,
    EmbeddingProviderFactory,
    F2LLMEmbeddingProvider,
    MockEmbeddingProvider,
    UpstageEmbeddingProvider,
    l2_normalize,
)
from .schemas import (
    AbstainPolicy,
    RetrievalOptions,
    RetrievalResponse,
    RetrievalResultItem,
    RetrievalScope,
)
from .service import RetrievalService
from .tokenizer import VietnameseTokenizer, normalize_vietnamese_text, tokenize_vietnamese
from .vector_store import SQLiteBlobVectorStore, VectorStore

__all__ = [
    "RetrievalService",
    "RetrievalScope",
    "RetrievalOptions",
    "RetrievalResponse",
    "RetrievalResultItem",
    "AbstainPolicy",
    "BM25Index",
    "BM25Match",
    "VietnameseTokenizer",
    "tokenize_vietnamese",
    "normalize_vietnamese_text",
    "VectorStore",
    "SQLiteBlobVectorStore",
    "EmbeddingProvider",
    "EmbeddingProviderFactory",
    "MockEmbeddingProvider",
    "UpstageEmbeddingProvider",
    "F2LLMEmbeddingProvider",
    "l2_normalize",
    "reciprocal_rank_fusion",
    "FusedResult",
]

