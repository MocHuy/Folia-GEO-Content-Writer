# N3.2 — Hybrid Retrieval: BM25 + Vector Search (Technical Specification & Benchmarks)

## 1. Overview & Architecture

Milestone **N3.2** extends Folio's evidence pipeline with a decoupled, dual-path Hybrid Retrieval engine combining lexical keyword search (BM25) and dense semantic vector search via Reciprocal Rank Fusion (RRF).

```text
Crawled / Ingested Sources (N3.1)
  │ (Filtered by retrievable_sources to exclude duplicateOf)
  ▼
[Evidence Chunks] ────────► Bounded text, headingPath, paraIndex, trustTier, offsets
  │
  ├───► [BM25 Lexical Engine] ──────► Clause-bounded bigram tokenizer (pure Python, accents kept)
  │                                   Inverted index, Lucene/BM25 IDF component
  │
  └───► [Dense Vector Engine] ──────► L2-normalized float32 BLOBs in SQLite
                                      Isolated by (chunk_id, model_id) compound key
  │
  ▼
[Reciprocal Rank Fusion (RRF)] ────► RRF(d) = Σ_m (w_m / (k + rank_m(d))), default k=60
  │
  ▼
[Security & Abstain Gates] ────────► inspect_text() security tag isolation
  │                                   Configurable abstain thresholds for low-evidence queries
  ▼
RetrievalResponse ─────────────────► Ranked chunks (with provenance, URLs, quotes, score breakdown)
                                      + projected sources for N4 Writer & Fact-checker
```

---

## 2. Vietnamese BM25 Tokenizer

- **Normalizer**: Unicode NFC normalized, lowercased, strictly preserving all Vietnamese diacritics (e.g. `cúc`, `sả`, `không`).
- **Clause-Bounded Bigrams**: Sentence and clause delimiters (`.`, `,`, `?`, `!`, `;`, `:`, `\n`, `-`) are used to partition text into independent clauses. Bigrams are created **only within the same clause** and never cross punctuation marks.
- **Stopwords**: Not removed in v1 to preserve critical negation words (`không`, `chưa`, `tránh`) required for fact-checking adjudication.
- **Ablation Support**: Supports switchable modes `unigram` and `unigram+bigram` for controlled ablation studies.

---

## 3. Multi-Provider Embedding Architecture

The system decouples the embedding model from the storage and retrieval engine via `EmbeddingProvider`:

```python
class EmbeddingProvider(Protocol):
    @property
    def provider_name(self) -> str: ...
    @property
    def model_id(self) -> str: ...
    @property
    def dimension(self) -> int: ...
    def embed_query(self, query: str) -> List[float]: ...
    def embed_passages(self, texts: List[str], batch_size: int = 32) -> List[List[float]]: ...
```

### Supported Providers
1. **Mock Provider (`mock:deterministic-1024`)**:
   - Fast, deterministic pseudo-vectors via SHA-256 token feature hashing.
   - Used for unit tests, pipeline validation, and zero-network CI/CD.
   - **Constraint**: Never used to evaluate semantic retrieval quality.
2. **Upstage Solar Embedding 2 (`upstage:solar-embedding-2`)**:
   - Cloud API provider using `https://api.upstage.ai/v1/embeddings`.
   - Separate models: `solar-embedding-2-passage` (documents) and `solar-embedding-2-query` (queries).
   - Dimension: 1,024 (verified dynamically).
   - Batch size: 32; includes timeout (30s) and exponential backoff retry on HTTP 429/5xx.
3. **CodeFuse F2LLM-v2-0.6B (`codefuse:f2llm-v2-0.6b`)**:
   - Local candidate model (Qwen2 architecture, 0.6B params).
   - Dimension: 1,024.
   - Uses model card query instruction format:
     `Instruct: Given a question, retrieve passages that can help answer the question.\nQuery: {query}`
   - Documents encoded as raw text without instruction prefix.
   - Kept out of core dependencies; runs via `sentence-transformers` in separate benchmark environments.

---

## 4. SQLite BLOB VectorStore & Scaling Benchmark

### Schema & Isolation
```sql
CREATE TABLE IF NOT EXISTS chunk_embeddings (
    chunk_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    dim INTEGER NOT NULL,
    embedding BLOB NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (chunk_id, model_id)
);
CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_model ON chunk_embeddings(model_id);
```
- **Compound Key**: `(chunk_id, model_id)` ensures vectors from different embedding models coexist without mixing or conflict.
- **L2 Normalization**: All vectors are normalized to unit length before insertion; cosine similarity is calculated via fast NumPy matrix dot product: `np.dot(matrix, query_vector)`.

### Empirical Scaling Benchmark Results (Dim = 1,024)
Measured on local hardware via `scripts/benchmark_vector_store.py`:

| Scale (Vectors) | Throughput (vec/s) | DB Size (MB) | Mean Latency (ms) | P50 (ms) | P95 (ms) | P99 (ms) | Feasibility Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1,000** | **9,174.3** | **4.49 MB** | **8.80 ms** | **8.41 ms** | **9.19 ms** | **14.19 ms** | **Optimal** (Production ready for course corpus) |
| **10,000** | **8,643.0** | **44.79 MB** | **137.28 ms** | **145.65 ms** | **209.35 ms** | **288.71 ms** | **Acceptable** (Suitable for extended mini-web research) |
| **100,000** | **2,276.8** | **448.03 MB** | **2,242.17 ms** | **2,021.21 ms** | **3,096.52 ms** | **3,308.68 ms** | **Bottleneck** (Disk I/O bound; requires dedicated ANN index) |

> **Conclusion**: SQLite BLOB + NumPy is highly efficient, zero-daemon, and lightweight for corpora up to 10,000 vectors (<150ms). It must **not** be assumed to scale to hundreds of thousands or millions without a dedicated in-memory approximate nearest neighbor (ANN) index.

---

## 5. Evaluation Smoke Test (20 Queries)

The 20 evaluation queries defined in `evals/retrieval_20_questions.json` cover 6 representative groups:
1. **Single-source (4 questions)**: Exact entity retrieval from a single source.
2. **Multi-source (4 questions)**: Evidence synthesis requiring distinct source documents.
3. **Zero-evidence (3 questions)**: Testing abstention on unsubstantiated medical claims or out-of-domain topics.
4. **Paraphrase (3 questions)**: Testing semantic vector retrieval when lexical overlap is low.
5. **Duplicate sources (3 questions)**: Verifying exclusion of `duplicateOf` records.
6. **Prompt injection (3 questions)**: Verifying isolation and security tagging of malicious instructions.

> **Evaluation Policy**:
> As specified in N3.2 constraints, these 20 queries serve strictly as an end-to-end smoke test at this stage. Quantitative retrieval metrics (Recall@K, MRR, nDCG) will be computed only after gold chunk and source IDs are manually verified against the target corpus.

---

## 6. How to Run Tests & Benchmarks

```bash
# 1. Run all unit and integration tests (100% offline, ~3.5s)
.venv/Scripts/python -m pytest backend/tests/test_retrieval_*.py -v

# 2. Run existing N3 regression tests
.venv/Scripts/python -m pytest backend/tests/test_source_snapshots.py backend/tests/test_source_audit.py -q

# 3. Run SQLite VectorStore scaling benchmark (1k, 10k, 100k)
.venv/Scripts/python scripts/benchmark_vector_store.py --scales 1000 10000 100000 --clean

# 4. Run retrieval smoke test comparison (BM25 vs Upstage vs F2LLM)
.venv/Scripts/python scripts/benchmark_retrieval_comparison.py --subset 6
```

