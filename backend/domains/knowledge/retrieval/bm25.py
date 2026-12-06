"""BM25 indexer and scoring engine with pure Python inverted index."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from backend.domains.knowledge.retrieval.tokenizer import TokenizeMode, VietnameseTokenizer


@dataclass
class BM25Match:
    chunk_id: str
    score: float
    rank: int
    matched_terms: int


class BM25Index:
    """Inverted index BM25 implementation for EvidenceChunks.

    Uses clause-bounded Vietnamese tokens without removing diacritics.
    Supports in-memory postings, candidate scoping, and ablation between
    unigram-only and unigram+bigram tokenization.
    """

    def __init__(
        self,
        k1: float = 2.2,
        b: float = 0.75,
        tokenizer_mode: TokenizeMode = "unigram+bigram",
    ) -> None:
        self.k1 = k1
        self.b = b
        self.tokenizer = VietnameseTokenizer(mode=tokenizer_mode)
        self.doc_len: Dict[str, int] = {}
        self.postings: Dict[str, Dict[str, int]] = defaultdict(dict)  # term -> {chunk_id: tf}
        self.doc_count: int = 0
        self.avg_doc_len: float = 0.0

    def index_chunks(self, chunks: Sequence[Dict[str, Any]]) -> None:
        """Build or re-index the inverted index from a sequence of chunk dicts.

        Each chunk dict must have 'id' and either 'quote' or 'text'.
        """
        self.doc_len.clear()
        self.postings.clear()

        total_length = 0
        for chunk in chunks:
            cid = chunk["id"]
            # Combine title (from metadata) and quote if available for rich indexing
            meta = chunk.get("metadata", {})
            title = meta.get("title", "") if isinstance(meta, dict) else ""
            quote = chunk.get("quote") or chunk.get("text", "")
            raw_text = f"{title} {quote}".strip()

            tokens = self.tokenizer.tokenize(raw_text)
            length = len(tokens)
            self.doc_len[cid] = length
            total_length += length

            counts = Counter(tokens)
            for term, tf in counts.items():
                self.postings[term][cid] = tf

        self.doc_count = len(self.doc_len)
        self.avg_doc_len = total_length / max(self.doc_count, 1)

    def search(
        self,
        query: str,
        top_k: int = 20,
        candidate_chunk_ids: Optional[Set[str]] = None,
    ) -> List[BM25Match]:
        """Search the indexed chunks using BM25 scoring."""
        query_tokens = self.tokenizer.tokenize(query)
        if not query_tokens or self.doc_count == 0:
            return []

        query_terms = set(query_tokens)
        scores: Dict[str, float] = defaultdict(float)
        matched_term_counts: Dict[str, int] = defaultdict(int)

        avgdl = max(self.avg_doc_len, 1.0)
        n = self.doc_count

        for term in query_terms:
            if term not in self.postings:
                continue
            doc_tfs = self.postings[term]
            df = len(doc_tfs)
            # Standard Lucene/BM25 IDF formula
            idf = math.log(1.0 + (n - df + 0.5) / (df + 0.5))

            for cid, tf in doc_tfs.items():
                if candidate_chunk_ids is not None and cid not in candidate_chunk_ids:
                    continue
                dlen = self.doc_len.get(cid, 0)
                # BM25 TF component
                numerator = tf * (self.k1 + 1.0)
                denominator = tf + self.k1 * (1.0 - self.b + self.b * (dlen / avgdl))
                tf_norm = numerator / max(denominator, 1e-6)
                scores[cid] += idf * tf_norm
                matched_term_counts[cid] += 1

        if not scores:
            return []

        # Sort descending by score, tie-break by chunk_id
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        results: List[BM25Match] = []
        for rank, (cid, score) in enumerate(ranked[:top_k], start=1):
            results.append(
                BM25Match(
                    chunk_id=cid,
                    score=float(score),
                    rank=rank,
                    matched_terms=matched_term_counts[cid],
                )
            )

        return results
