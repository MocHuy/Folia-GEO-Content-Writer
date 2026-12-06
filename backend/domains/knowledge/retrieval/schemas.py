"""Retrieval contracts, request/response models, and score structures for N3.2."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


@dataclass
class RetrievalScope:
    """Scope filtering for targeted evidence search."""
    source_ids: Optional[List[str]] = None
    collection: Optional[str] = None
    origin: Optional[str] = None
    trust_tiers: Optional[List[str]] = None
    exclude_duplicates: bool = True
    snapshot_version: str = "latest"


@dataclass
class AbstainPolicy:
    """Configurable confidence thresholds for abstaining on low-evidence queries."""
    enabled: bool = False
    min_vector_similarity: Optional[float] = None
    min_bm25_score: Optional[float] = None
    min_rrf_score: Optional[float] = None
    min_matched_terms: int = 0


@dataclass
class RetrievalOptions:
    """Runtime options for the retrieval service."""
    method: str = "hybrid"  # "hybrid" | "bm25" | "vector"
    include_suspicious: bool = False
    max_sources: int = 4
    bm25_depth: int = 20
    vector_depth: int = 20
    rrf_k: int = 60
    bm25_weight: float = 1.0
    vector_weight: float = 1.0
    tokenizer_mode: str = "unigram+bigram"  # "unigram" | "unigram+bigram"
    abstain_policy: AbstainPolicy = field(default_factory=AbstainPolicy)
    # Experiment only; default remains disabled until measured improvement.
    reranker: Optional[Callable] = None


@dataclass
class RetrievalResultItem:
    """Ranked evidence chunk with full provenance and score breakdown."""
    rank: int
    score: float
    chunk_id: str
    source_id: str
    snapshot_id: str
    original_url: Optional[str]
    quote: str
    start_offset: int
    end_offset: int
    heading_path: List[str]
    para_index: int
    trust_tier: Optional[str]
    domain: Optional[str]
    metadata: Dict[str, Any]
    security: Dict[str, Any]
    scores: Dict[str, Any]  # bm25Score, bm25Rank, vectorSimilarity, vectorRank, rrfScore
    effective_trust_tier: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.chunk_id,
            "rank": self.rank,
            "score": self.score,
            "chunkId": self.chunk_id,
            "sourceId": self.source_id,
            "snapshotId": self.snapshot_id,
            "originalUrl": self.original_url,
            "quote": self.quote,
            "startOffset": self.start_offset,
            "endOffset": self.end_offset,
            "headingPath": list(self.heading_path),
            "paraIndex": self.para_index,
            "trustTier": self.trust_tier,
            "effectiveTrustTier": self.effective_trust_tier,
            "domain": self.domain,
            "metadata": self.metadata,
            "security": self.security,
            "scores": self.scores,
        }


@dataclass
class RetrievalResponse:
    """Complete retrieval payload compatible with N4 Writer and audit logs."""
    query: str
    method: str
    total_candidates: int
    excluded_chunks: int
    results: List[RetrievalResultItem]
    sources: List[Dict[str, Any]]
    abstained: bool = False
    abstain_reason: Optional[str] = None
    stats: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "method": self.method,
            "totalCandidates": self.total_candidates,
            "excludedChunks": self.excluded_chunks,
            "abstained": self.abstained,
            "abstainReason": self.abstain_reason,
            "results": [item.to_dict() for item in self.results],
            "sources": self.sources,
            "chunks": [item.to_dict() for item in self.results],  # Backward compatibility
            "stats": self.stats,
        }
