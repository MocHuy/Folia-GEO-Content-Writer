"""Benchmark script for SQLiteBlobVectorStore at 1k, 10k, and 100k vectors."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path
from typing import List, Tuple

# Ensure project root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from backend.domains.knowledge.retrieval.provider import l2_normalize
from backend.domains.knowledge.retrieval.vector_store import SQLiteBlobVectorStore


def generate_synthetic_vectors(count: int, dim: int = 1024) -> List[Tuple[str, List[float]]]:
    """Generate synthetic L2-normalized float32 vectors."""
    # Use deterministic RNG for reproducibility
    rng = np.random.default_rng(42)
    raw = rng.standard_normal((count, dim), dtype=np.float32)
    norms = np.linalg.norm(raw, axis=1, keepdims=True)
    normalized = raw / np.maximum(norms, 1e-12)
    return [(f"synthetic_chunk_{i}", normalized[i].tolist()) for i in range(count)]


def run_scale_benchmark(scale: int, dim: int, work_dir: Path) -> dict:
    db_path = work_dir / f"vector_benchmark_{scale}.sqlite3"
    if db_path.exists():
        db_path.unlink()

    store = SQLiteBlobVectorStore(str(db_path))
    model_id = "benchmark:scale-test"

    print(f"\n--- Benchmarking Scale: {scale:,} vectors (dim={dim}) ---")

    # 1. Generation
    t0 = time.monotonic()
    items = generate_synthetic_vectors(scale, dim=dim)
    gen_time = time.monotonic() - t0
    print(f"Generated {scale:,} vectors in {gen_time:.2f}s")

    # 2. Ingestion / Batch Save
    batch_size = 2000
    t0 = time.monotonic()
    total_saved = 0
    for i in range(0, scale, batch_size):
        batch = items[i : i + batch_size]
        total_saved += store.save_embeddings(model_id, batch)
    ingest_time = time.monotonic() - t0
    throughput = scale / max(ingest_time, 0.001)
    file_size_mb = db_path.stat().st_size / (1024 * 1024)
    print(f"Ingested {total_saved:,} vectors in {ingest_time:.2f}s ({throughput:,.1f} vectors/s)")
    print(f"Database size: {file_size_mb:.2f} MB ({file_size_mb * 1024 / scale:.2f} KB/vector)")

    # 3. Query Latency
    num_queries = 20 if scale <= 10000 else 5
    query_rng = np.random.default_rng(123)
    query_samples = query_rng.standard_normal((num_queries, dim), dtype=np.float32)
    query_norms = np.linalg.norm(query_samples, axis=1, keepdims=True)
    query_vectors = (query_samples / np.maximum(query_norms, 1e-12)).tolist()

    print(f"Executing {num_queries} test search queries on {scale:,} vectors...", flush=True)

    latencies_ms = []
    for idx, q_vec in enumerate(query_vectors):
        t_start = time.perf_counter()
        results = store.search(model_id, q_vec, top_k=10)
        t_end = time.perf_counter()
        latencies_ms.append((t_end - t_start) * 1000.0)

    latencies_arr = np.array(latencies_ms)
    p50 = float(np.percentile(latencies_arr, 50))
    p95 = float(np.percentile(latencies_arr, 95))
    p99 = float(np.percentile(latencies_arr, 99))
    mean_lat = float(np.mean(latencies_arr))

    print(f"Search Latency (Top-10): Mean={mean_lat:.2f}ms | P50={p50:.2f}ms | P95={p95:.2f}ms | P99={p99:.2f}ms", flush=True)

    return {
        "scale": scale,
        "dimension": dim,
        "ingest_time_s": round(ingest_time, 2),
        "throughput_vec_per_s": round(throughput, 1),
        "file_size_mb": round(file_size_mb, 2),
        "mean_latency_ms": round(mean_lat, 2),
        "p50_latency_ms": round(p50, 2),
        "p95_latency_ms": round(p95, 2),
        "p99_latency_ms": round(p99, 2),
    }


def main():
    parser = argparse.ArgumentParser(description="Benchmark SQLiteBlobVectorStore performance.")
    parser.add_argument("--scales", nargs="+", type=int, default=[1000, 10000, 100000], help="Scales to test")
    parser.add_argument("--dim", type=int, default=1024, help="Embedding dimension")
    parser.add_argument("--clean", action="store_true", help="Remove test databases after benchmark")
    args = parser.parse_args()

    work_dir = Path(".local/benchmark_vector_store")
    work_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for scale in args.scales:
        res = run_scale_benchmark(scale, args.dim, work_dir)
        results.append(res)

    print("\n" + "=" * 90)
    print("SQLITE BLOB VECTOR STORE BENCHMARK SUMMARY (Dim = 1,024)")
    print("=" * 90)
    print(f"{'Scale (Vectors)':<18} | {'Throughput (vec/s)':<20} | {'DB Size (MB)':<14} | {'P50 (ms)':<10} | {'P95 (ms)':<10} | {'P99 (ms)':<10}")
    print("-" * 90)
    for r in results:
        print(f"{r['scale']:<18,d} | {r['throughput_vec_per_s']:<20,.1f} | {r['file_size_mb']:<14.2f} | {r['p50_latency_ms']:<10.2f} | {r['p95_latency_ms']:<10.2f} | {r['p99_latency_ms']:<10.2f}")
    print("=" * 90)

    if args.clean:
        shutil.rmtree(work_dir, ignore_errors=True)
        print("Cleaned up benchmark databases.")


if __name__ == "__main__":
    main()
