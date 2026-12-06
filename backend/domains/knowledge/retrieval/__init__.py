"""N3.2 Hybrid Retrieval Package: BM25, Dense Vector Search, RRF Fusion, and Scope Filtering."""

from backend.domains.knowledge.retrieval.bm25 import BM25Index, BM25Match
from backend.domains.knowledge.retrieval.fusion import FusedResult, reciprocal_rank_fusion
from backend.domains.knowledge.retrieval.provider import (
    EmbeddingProvider,
    EmbeddingProviderFactory,
    F2LLMEmbeddingProvider,
    MockEmbeddingProvider,
    UpstageEmbeddingProvider,
    l2_normalize,
)
from backend.domains.knowledge.retrieval.schemas import (
    AbstainPolicy,
    RetrievalOptions,
    RetrievalResponse,
    RetrievalResultItem,
    RetrievalScope,
)
from backend.domains.knowledge.retrieval.service import RetrievalService
from backend.domains.knowledge.retrieval.tokenizer import VietnameseTokenizer, normalize_vietnamese_text, tokenize_vietnamese
from backend.domains.knowledge.retrieval.pgvector_store import PgVectorStore
from backend.domains.knowledge.retrieval.vector_store import SQLiteBlobVectorStore, VectorStore, create_vector_store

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
    "PgVectorStore",
    "create_vector_store",
    "EmbeddingProvider",
    "EmbeddingProviderFactory",
    "MockEmbeddingProvider",
    "UpstageEmbeddingProvider",
    "F2LLMEmbeddingProvider",
    "l2_normalize",
    "reciprocal_rank_fusion",
    "FusedResult",
]
