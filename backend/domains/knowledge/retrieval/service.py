"""Unified retrieval service combining BM25, dense vector search, RRF fusion, and security gates."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence, Set

from backend.domains.knowledge.source_retrieval import inspect_text, retrievable_sources, snapshot
from backend.domains.knowledge.retrieval.bm25 import BM25Index
from backend.domains.knowledge.retrieval.fusion import reciprocal_rank_fusion
from backend.domains.knowledge.retrieval.provider import EmbeddingProvider, EmbeddingProviderFactory
from backend.domains.knowledge.retrieval.schemas import (
    AbstainPolicy,
    RetrievalOptions,
    RetrievalResponse,
    RetrievalResultItem,
    RetrievalScope,
)
from backend.domains.knowledge.retrieval.vector_store import VectorStore, create_vector_store


class RetrievalService:
    """Core hybrid retrieval engine for Folio GEO Content Writer.

    Coordinates:
    - Pure Python Vietnamese BM25 indexing (clause-bounded bigrams)
    - Dense vector search across isolated embedding spaces (via compound key)
    - Reciprocal Rank Fusion (RRF)
    - Source deduplication and security filtering (untrusted data isolation)
    - Configurable abstain policy
    """

    def __init__(
        self,
        vector_store: Optional[VectorStore] = None,
        embedding_provider: Optional[EmbeddingProvider] = None,
        db_path_or_store: Any = None,
    ) -> None:
        self.vector_store: VectorStore = (
            vector_store or create_vector_store(db_path_or_store)
        )
        self.embedding_provider: EmbeddingProvider = (
            embedding_provider or EmbeddingProviderFactory.create()
        )
        self.bm25_index = BM25Index()
        self._indexed_chunks: Dict[str, Dict[str, Any]] = {}
        self._indexed_sources: Dict[str, Dict[str, Any]] = {}

    def index_sources(
        self,
        sources: Sequence[Dict[str, Any]],
        embed_vectors: bool = True,
        batch_size: int = 32,
    ) -> int:
        """Index a list of sources for both BM25 and Vector Search.

        Excludes sources marked as duplicateOf (N3.1 deduplication).
        Derives or reuses chunks with exact offsets and heading context.
        """
        valid_sources = retrievable_sources(sources)
        self._indexed_sources.clear()
        self._indexed_chunks.clear()

        all_chunks: List[Dict[str, Any]] = []
        for s in valid_sources:
            # Generate or reuse snapshot structure
            snap = snapshot(s)
            self._indexed_sources[snap["id"]] = snap
            for c in snap["chunks"]:
                self._indexed_chunks[c["id"]] = c
                all_chunks.append(c)

        # 1. Build BM25 Index
        self.bm25_index.index_chunks(all_chunks)
        from backend.shared.crypto_utils import digest
        self._vector_keys = {c['id']: 'text:' + digest(c['quote']) for c in all_chunks}

        # 2. Build or update Vector Index if enabled
        if embed_vectors and all_chunks:
            model_id = self.embedding_provider.model_id
            # Cache by exact text and embedding space, retaining each URL's chunk identity.
            keys = self._vector_keys
            cached = self.vector_store.get_embeddings(model_id, set(keys.values())) if hasattr(self.vector_store, 'get_embeddings') else {}
            missing = {keys[c['id']]: c['quote'] for c in all_chunks if keys[c['id']] not in cached}
            if missing:
                vectors = self.embedding_provider.embed_passages(list(missing.values()), batch_size=batch_size)
                items = list(zip(missing, vectors))
                self.vector_store.save_embeddings(model_id, items)
                cached.update(items)
            self._vector_keys = keys

        return len(all_chunks)

    def retrieve(
        self,
        query: str,
        sources: Optional[Sequence[Dict[str, Any]]] = None,
        scope: Optional[RetrievalScope] = None,
        top_k: int = 12,
        options: Optional[RetrievalOptions] = None,
    ) -> RetrievalResponse:
        """Execute hybrid or single-method retrieval over candidate evidence."""
        start_time = time.monotonic()
        opts = options or RetrievalOptions()
        query = query.strip() if query else ""

        if not query:
            return RetrievalResponse(
                query="",
                method=opts.method,
                total_candidates=0,
                excluded_chunks=0,
                results=[],
                sources=[],
                abstained=True,
                abstain_reason="empty_query",
                stats={"latencyMs": 0.0},
            )

        # If ad-hoc sources are provided, index them
        if sources is not None:
            self.index_sources(sources, embed_vectors=(opts.method != "bm25"))

        # Determine candidate chunks applying scope
        candidate_ids: Set[str] = set()
        excluded_suspicious_count = 0

        for cid, chunk in self._indexed_chunks.items():
            # Security filter: exclude suspicious chunks from prompt unless requested
            is_suspicious = chunk.get("security", {}).get("suspicious", False)
            if is_suspicious and not opts.include_suspicious:
                excluded_suspicious_count += 1
                continue

            # Scope filtering
            if scope:
                if scope.source_ids and chunk["sourceId"] not in scope.source_ids:
                    continue
                if scope.trust_tiers and chunk.get("trustTier") not in scope.trust_tiers:
                    continue
                if scope.origin and chunk.get("metadata", {}).get("origin") != scope.origin:
                    continue

            candidate_ids.add(cid)

        total_candidates = len(self._indexed_chunks)
        method = opts.method.lower()

        # 1. Lexical BM25 Search
        bm25_matches = []
        if method in ("hybrid", "bm25") and candidate_ids:
            bm25_matches = self.bm25_index.search(
                query=query,
                top_k=opts.bm25_depth,
                candidate_chunk_ids=candidate_ids,
            )

        # 2. Dense Vector Search
        vector_matches = []
        if method in ("hybrid", "vector") and candidate_ids:
            query_vector = self.embedding_provider.embed_query(query)
            vector_matches = self.vector_store.search(
                model_id=self.embedding_provider.model_id,
                query_vector=query_vector,
                top_k=opts.vector_depth,
                candidate_chunk_ids={getattr(self, '_vector_keys', {}).get(cid, cid) for cid in candidate_ids},
            )
            by_key = {}
            for cid in candidate_ids:
                by_key.setdefault(getattr(self, '_vector_keys', {}).get(cid, cid), []).append(cid)
            vector_matches = [(cid, sim, rank) for key, sim, rank in vector_matches for cid in sorted(by_key.get(key, []))]

        # 3. Fusion or Direct Selection
        if method == "hybrid":
            fused = reciprocal_rank_fusion(
                bm25_matches=bm25_matches,
                vector_matches=vector_matches,
                k=opts.rrf_k,
                bm25_weight=opts.bm25_weight,
                vector_weight=opts.vector_weight,
                top_k=top_k * 2,  # candidate pool before source capping
            )
        elif method == "bm25":
            fused = [
                type("FusedItem", (), {
                    "chunk_id": m.chunk_id,
                    "rrf_score": m.score,
                    "rank": m.rank,
                    "bm25_rank": m.rank,
                    "bm25_score": m.score,
                    "vector_rank": None,
                    "vector_similarity": None,
                })()
                for m in bm25_matches
            ]
        else:  # "vector"
            fused = [
                type("FusedItem", (), {
                    "chunk_id": cid,
                    "rrf_score": sim,
                    "rank": rank,
                    "bm25_rank": None,
                    "bm25_score": None,
                    "vector_rank": rank,
                    "vector_similarity": sim,
                })()
                for cid, sim, rank in vector_matches
            ]

        # Optional reranking runs on the candidate pool before acceptance and capping.
        if opts.reranker is not None:
            ranked_ids = opts.reranker(query, [self._indexed_chunks[item.chunk_id] for item in fused])
            by_id = {item.chunk_id: item for item in fused}
            if len(ranked_ids) != len(by_id) or set(ranked_ids) != set(by_id):
                raise ValueError('Reranker must return a permutation of candidate IDs.')
            fused = [by_id[cid] for cid in ranked_ids]

        # Numeric gates apply to EACH candidate. Missing required components fail closed.
        policy = opts.abstain_policy
        scored_pool = list(fused)
        rejected_by_policy = []
        if policy.enabled:
            from .tokenizer import VietnameseTokenizer
            tokenize = VietnameseTokenizer(mode="unigram").tokenize
            query_terms = set(tokenize(query))
            accepted = []
            for item in fused:
                checks = ((policy.min_vector_similarity, getattr(item, 'vector_similarity', None)),
                          (policy.min_bm25_score, getattr(item, 'bm25_score', None)),
                          (policy.min_rrf_score, getattr(item, 'rrf_score', None)))
                reasons = ['missing_or_below_threshold' for threshold, value in checks
                           if threshold is not None and (value is None or value < threshold)]
                if policy.min_matched_terms:
                    terms = set(tokenize(self._indexed_chunks[item.chunk_id]['quote']))
                    if len(query_terms & terms) < policy.min_matched_terms:
                        reasons.append('insufficient_matched_terms')
                if reasons:
                    rejected_by_policy.append({'chunkId': item.chunk_id, 'reasons': reasons})
                else:
                    accepted.append(item)
            fused = accepted

        # 5. Cap results and max sources
        selected_results: List[RetrievalResultItem] = []
        selected_source_ids: List[str] = []

        for item in fused:
            cid = item.chunk_id
            chunk = self._indexed_chunks.get(cid)
            if not chunk:
                continue

            sid = chunk["sourceId"]
            if sid not in selected_source_ids:
                if len(selected_source_ids) >= opts.max_sources:
                    continue
                selected_source_ids.append(sid)

            selected_results.append(
                RetrievalResultItem(
                    rank=len(selected_results) + 1,
                    score=float(item.rrf_score),
                    chunk_id=cid,
                    source_id=sid,
                    snapshot_id=chunk["snapshotId"],
                    original_url=chunk.get("originalUrl"),
                    quote=chunk["quote"],
                    start_offset=chunk.get("start", chunk.get("startOffset", 0)),
                    end_offset=chunk.get("end", chunk.get("endOffset", 0)),
                    heading_path=chunk.get("headingPath", []),
                    para_index=chunk.get("paraIndex", 0),
                    trust_tier=chunk.get("trustTier"),
                    effective_trust_tier=chunk.get('effectiveTrustTier'),
                    domain=chunk.get('domain') or chunk.get("metadata", {}).get("domain"),
                    metadata=dict(chunk.get("metadata", {})),
                    security=chunk.get("security", {"suspicious": False, "reasons": []}),
                    scores={
                        "rrfScore": float(item.rrf_score),
                        "bm25Rank": getattr(item, "bm25_rank", None),
                        "bm25Score": getattr(item, "bm25_score", None),
                        "vectorRank": getattr(item, "vector_rank", None),
                        "vectorSimilarity": getattr(item, "vector_similarity", None),
                    },
                )
            )

            if len(selected_results) >= top_k:
                break

        # 6. Format projected sources for N4 Writer & downstream consumers
        projected_sources = []
        for sid in selected_source_ids:
            raw_source = self._indexed_sources.get(sid, {})
            matching_chunks = [
                r.to_dict() for r in selected_results if r.source_id == sid
            ]
            projected_sources.append({
                **raw_source,
                "selectedText": "\n".join(r["quote"] for r in matching_chunks),
                "chunks": matching_chunks,
            })

        elapsed = (time.monotonic() - start_time) * 1000.0
        return RetrievalResponse(
            query=query,
            method=f"{method}-rrf" if method == "hybrid" else method,
            total_candidates=total_candidates,
            excluded_chunks=excluded_suspicious_count,
            results=selected_results,
            sources=projected_sources,
            abstained=len(selected_results) == 0,
            abstain_reason=("insufficient_evidence" if rejected_by_policy else "no_matches") if len(selected_results) == 0 else None,
            stats={
                'candidateTrace': [
                    {'chunkId': item.chunk_id, 'sourceId': self._indexed_chunks[item.chunk_id]['sourceId'],
                     'scores': {'rrfScore': float(item.rrf_score),
                                'bm25Score': getattr(item, 'bm25_score', None),
                                'vectorSimilarity': getattr(item, 'vector_similarity', None)},
                     'selected': item.chunk_id in {r.chunk_id for r in selected_results},
                     'reason': ('selected' if item.chunk_id in {r.chunk_id for r in selected_results}
                                else 'threshold_rejected' if any(r['chunkId'] == item.chunk_id for r in rejected_by_policy)
                                else 'rank_or_source_limit')}
                    for item in scored_pool],
                "latencyMs": round(elapsed, 2),
                "rejections": rejected_by_policy,
                "reranked": opts.reranker is not None,
                "bm25Count": len(bm25_matches),
                "vectorCount": len(vector_matches),
                "modelId": self.embedding_provider.model_id,
            },
        )
