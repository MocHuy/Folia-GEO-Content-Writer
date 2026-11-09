"""Reciprocal Rank Fusion (RRF) for combining lexical and semantic search results."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class FusedResult:
    chunk_id: str
    rrf_score: float
    rank: int
    bm25_rank: Optional[int] = None
    bm25_score: Optional[float] = None
    vector_rank: Optional[int] = None
    vector_similarity: Optional[float] = None


def reciprocal_rank_fusion(
    bm25_matches: List[Any],  # List[BM25Match] or (chunk_id, score, rank)
    vector_matches: List[Tuple[str, float, int]],  # List of (chunk_id, similarity, rank)
    k: int = 60,
    bm25_weight: float = 1.0,
    vector_weight: float = 1.0,
    top_k: int = 20,
) -> List[FusedResult]:
    """Fuse BM25 and Vector rankings using standard Reciprocal Rank Fusion.
    
    Formula: RRF_score(d) = Σ_m (w_m / (k + rank_m(d)))
    """
    scores: Dict[str, float] = {}
    details: Dict[str, Dict[str, Any]] = {}

    # 1. Process BM25 matches
    for item in bm25_matches:
        if hasattr(item, "chunk_id"):
            cid = item.chunk_id
            b_score = float(item.score)
            b_rank = int(item.rank)
        else:
            cid, b_score, b_rank = item[0], float(item[1]), int(item[2])

        scores[cid] = scores.get(cid, 0.0) + (bm25_weight / (k + b_rank))
        details.setdefault(cid, {})["bm25_rank"] = b_rank
        details[cid]["bm25_score"] = b_score

    # 2. Process Vector matches
    for cid, v_sim, v_rank in vector_matches:
        scores[cid] = scores.get(cid, 0.0) + (vector_weight / (k + v_rank))
        details.setdefault(cid, {})["vector_rank"] = v_rank
        details[cid]["vector_similarity"] = float(v_sim)

    if not scores:
        return []

    # 3. Sort by RRF score descending, tie-break by chunk_id
    ranked = sorted(scores.items(), key=lambda x: (-x[1], x[0]))

    results: List[FusedResult] = []
    for rank, (cid, score) in enumerate(ranked[:top_k], start=1):
        info = details.get(cid, {})
        results.append(
            FusedResult(
                chunk_id=cid,
                rrf_score=float(score),
                rank=rank,
                bm25_rank=info.get("bm25_rank"),
                bm25_score=info.get("bm25_score"),
                vector_rank=info.get("vector_rank"),
                vector_similarity=info.get("vector_similarity"),
            )
        )

    return results

