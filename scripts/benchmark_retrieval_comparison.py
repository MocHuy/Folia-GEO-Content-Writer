"""Benchmark runner comparing BM25, BM25 + Upstage, and BM25 + F2LLM under identical conditions.

IMPORTANT: Strictly treats the 20 evaluation questions as a smoke test.
Does NOT compute synthetic Recall@K, MRR, or nDCG until gold evidence is manually confirmed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.domains.knowledge.retrieval.provider import (
    EmbeddingProvider,
    F2LLMEmbeddingProvider,
    MockEmbeddingProvider,
    UpstageEmbeddingProvider,
)
from backend.domains.knowledge.retrieval.schemas import AbstainPolicy, RetrievalOptions, RetrievalScope
from backend.domains.knowledge.retrieval.service import RetrievalService
from backend.domains.knowledge.retrieval.vector_store import SQLiteBlobVectorStore


def load_corpus(subset_count: int | None = None) -> List[Dict[str, Any]]:
    sources_path = Path("data/runtime/sources.json")
    if not sources_path.exists():
        raise FileNotFoundError(f"Missing corpus file: {sources_path}")
    raw = json.loads(sources_path.read_text(encoding="utf-8"))
    if subset_count is not None and subset_count > 0:
        return raw[:subset_count]
    return raw


def load_smoke_questions() -> List[Dict[str, Any]]:
    eval_path = Path("evals/retrieval_20_questions.json")
    if not eval_path.exists():
        raise FileNotFoundError(f"Missing evaluation questions: {eval_path}")
    data = json.loads(eval_path.read_text(encoding="utf-8"))
    return data.get("questions", [])


def create_retrieval_service_for_model(
    provider_type: str,
    db_path: Path,
    upstage_key: str = "",
) -> RetrievalService:
    store = SQLiteBlobVectorStore(str(db_path))

    if provider_type == "upstage" and upstage_key:
        provider = UpstageEmbeddingProvider(api_key=upstage_key)
    elif provider_type == "f2llm":
        try:
            provider = F2LLMEmbeddingProvider()
            # Test if model backend is available
            provider._ensure_model()
        except (ImportError, Exception):
            # Fallback to Mock configured with F2LLM's space ID and dim for offline smoke testing
            print("Notice: 'sentence-transformers' not installed in core env; using offline deterministic F2LLM stub.")
            provider = MockEmbeddingProvider(
                model_id="codefuse:f2llm-v2-0.6b",
                dimension=1024,
            )
    else:
        # Default mock for Upstage simulation if no API key
        if provider_type == "upstage" and not upstage_key:
            print("Notice: UPSTAGE_API_KEY absent; using offline deterministic Upstage stub.")
        provider = MockEmbeddingProvider(
            model_id="upstage:solar-embedding-2" if provider_type == "upstage" else "mock:default",
            dimension=1024,
        )

    return RetrievalService(vector_store=store, embedding_provider=provider)


def run_smoke_comparison(
    subset_count: int | None = 6,
    upstage_key: str = "",
) -> Dict[str, Any]:
    corpus = load_corpus(subset_count)
    questions = load_smoke_questions()

    work_dir = Path(".local/benchmark_retrieval")
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Setup services
    service_bm25 = create_retrieval_service_for_model("mock", work_dir / "bm25.sqlite3")
    service_upstage = create_retrieval_service_for_model("upstage", work_dir / "upstage.sqlite3", upstage_key)
    service_f2llm = create_retrieval_service_for_model("f2llm", work_dir / "f2llm.sqlite3")

    # 2. Index representative subset under identical conditions
    print(f"\nIndexing {len(corpus)} sources into all three configurations...")
    service_bm25.index_sources(corpus, embed_vectors=False)
    service_upstage.index_sources(corpus, embed_vectors=True)
    service_f2llm.index_sources(corpus, embed_vectors=True)

    configs = {
        "BM25": (service_bm25, RetrievalOptions(method="bm25")),
        "BM25+Upstage": (service_upstage, RetrievalOptions(method="hybrid")),
        "BM25+F2LLM": (service_f2llm, RetrievalOptions(method="hybrid")),
    }

    report = {
        "benchmark_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "corpus_source_count": len(corpus),
        "total_questions": len(questions),
        "questions": [],
    }

    print("\n" + "=" * 90)
    print(f"{'ID':<5} | {'Group':<14} | {'Query (First 35 chars)':<35} | {'BM25 Top-1':<12} | {'Upstage Top-1':<13} | {'F2LLM Top-1':<12}")
    print("-" * 90)

    for q in questions:
        qid = q["id"]
        group = q["group"]
        query_text = q["question"]

        q_entry = {
            "id": qid,
            "group": group,
            "query": query_text,
            "results": {},
        }

        top1_by_config = {}
        for cfg_name, (svc, opts) in configs.items():
            t0 = time.perf_counter()
            resp = svc.retrieve(query=query_text, options=opts, top_k=5)
            lat_ms = (time.perf_counter() - t0) * 1000.0

            top1_id = resp.results[0].chunk_id.split(":")[-1] if resp.results else "(none)"
            top1_by_config[cfg_name] = top1_id

            q_entry["results"][cfg_name] = {
                "top_k_chunks": [r.chunk_id for r in resp.results],
                "top_scores": [round(r.score, 4) for r in resp.results],
                "abstained": resp.abstained,
                "latency_ms": round(lat_ms, 2),
            }

        short_q = query_text[:32] + "..." if len(query_text) > 35 else query_text
        print(f"{qid:<5} | {group:<14} | {short_q:<35} | {top1_by_config.get('BM25', '-'):<12} | {top1_by_config.get('BM25+Upstage', '-'):<13} | {top1_by_config.get('BM25+F2LLM', '-'):<12}")
        report["questions"].append(q_entry)

    print("=" * 90)
    out_file = work_dir / "smoke_comparison_report.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDetailed smoke test report saved to: {out_file}")
    return report


def main():
    parser = argparse.ArgumentParser(description="Run side-by-side comparison of BM25 vs Hybrid.")
    parser.add_argument("--subset", type=int, default=6, help="Number of sources to index for representative subset")
    parser.add_argument("--upstage-key", type=str, default="", help="Optional Upstage API key")
    args = parser.parse_args()

    key = args.upstage_key or os.environ.get("UPSTAGE_API_KEY", "")
    run_smoke_comparison(subset_count=args.subset, upstage_key=key)


if __name__ == "__main__":
    main()
