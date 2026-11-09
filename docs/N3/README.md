# N3.1 Source Ingestion, Snapshot Versioning & Evidence Pipeline

## 1. Overview

Milestone **N3.1** establishes the foundational source ingestion, versioning, quality assurance, and provenance infrastructure for Folio. It ensures all evidence used in AI writing, fact-checking, and editorial review is immutable, traceable, verifiable against original raw HTML, and free of duplicate noise.

```text
Crawled URL / User Input
  │
  ▼
[1. Fetch & Retry Engine] ───► Logs to `source_fetch_log` (append-only)
  │                            (records each attempt, retry, cache-hit)
  ▼
[2. Raw HTML Sidecar] ───────► Saved to `.local/raw-snapshots/sha256_*.html`
  │                            (SHA-256 hashed; never in SQLite or AI prompt)
  ▼
[3. ArticleHTML Extractor] ──► Preserves headings, tables, lists, captions
  │                            Quality metrics: rawCounts, extractedCounts, textRatio, lossWarnings
  ▼
[4. Immutable Snapshots] ────► Stored in `source_snapshots` (append-only)
  │                            Protected by SQLite triggers (no UPDATE, no DELETE)
  ▼
[5. Duplicate Detection] ────► Marks identical content >= 200 chars with `duplicateOf`
  │                            `retrievable_sources()` excludes duplicates from retrieval
  ▼
[6. Evidence Chunks] ────────► Offsets, quotes, headingPath, paraIndex, trustTier
```

---

## 2. Ingestion Pipeline & Lifecycle

When a web source is fetched via `POST /research/fetch` or discovered via `POST /research/search`:

1. **Attempt Logging**: A UUID `fetchCallId` is generated. Every network attempt, retry, and cache hit is recorded in the append-only `source_fetch_log` table.
2. **Shared Deadline**: All retries for a logical fetch share the existing 15-second timeout. Retryable errors (e.g. 5xx, timeouts) retry up to 2 times. Non-retryable errors (4xx client errors, blocked domains) terminate immediately.
3. **Cache Hit Logging**: If a requested URL has already been fetched and cached, it is logged with `stage: "cache"` and `outcome: "cache-hit"`. Cache hits do not count as network attempts.
4. **URL Provenance**: `requestedUrl` and `finalUrl` (after redirects) are recorded separately.

---

## 3. Raw HTML Retention & Sidecar Storage

To support auditing, debugging, and future extraction improvements without bloating the database:

- Raw HTML is saved as a sidecar file at `.local/raw-snapshots/sha256_{clean_id}.html`.
- Sidecars are verified using SHA-256 hash digests (`rawHtml.hash`).
- **Security & Performance Boundary**: Raw HTML files **never** enter SQLite and **never** enter AI prompt contexts. Only cleaned, normalized text is indexed and retrieved.

---

## 4. Enhanced Parser & Extraction Quality Checks

The `ArticleHTML` extractor (`backend/research_fetch.py`) preserves rich article structures:

- **Headings**: Preserves Markdown-style headings (`# `, `## `, `### `) and maintains a hierarchical `headingPath` attached to each evidence chunk.
- **Tables**: Preserves `<td>` and `<th>` cells separated by ` | ` and rows by `\n`.
- **Lists**: Preserves unordered and ordered list items with `• ` prefixes.
- **Captions**: Captures `<figcaption>` and table/figure captions with `[Chú thích: ...]`.
- **Paragraphs**: Retains structural paragraph spacing and provides sequential `paraIndex` tracking.

### Quality Metrics & Loss Detection

Each snapshot includes an `extraction` block validated against `ExtractionQuality.schema.json`:

- `rawCounts`: Raw counts of tables, headings, lists, and images in the original HTML.
- `extractedCounts`: Counts successfully extracted into the cleaned text.
- `textRatio`: Ratio of extracted text characters to total raw HTML length.
- `usedMainContent`: Boolean indicating whether extraction found an `<article>`/`<main>` wrapper or fell back to the whole body.
- `lossWarnings`: Automated warnings flagged when:
  - Tables present in HTML are missing from cleaned text (`tables_lost`).
  - Headings present in HTML are missing (`headings_lost`).
  - Lists present in HTML are missing (`lists_lost`).
  - Text ratio is unusually low (< 5%) on non-trivial pages (`low_text_ratio`).
  - Extraction fell back to whole body extraction (`fallback_whole_body`).

---

## 5. Immutable Snapshot Versioning

Snapshots are stored in the append-only `source_snapshots` table:

```sql
CREATE TABLE IF NOT EXISTS source_snapshots (
  id TEXT PRIMARY KEY,
  source_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  captured_at TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  raw_html_hash TEXT,
  raw_html_path TEXT,
  fetch_call_id TEXT,
  data TEXT NOT NULL
);
```

### Database-Level Immutability

SQLite triggers prevent modification or deletion of historical snapshots:

```sql
CREATE TRIGGER IF NOT EXISTS source_snapshots_no_update
BEFORE UPDATE ON source_snapshots
BEGIN
  SELECT RAISE(FAIL, 'source_snapshots is append-only: updates are prohibited');
END;

CREATE TRIGGER IF NOT EXISTS source_snapshots_no_delete
BEFORE DELETE ON source_snapshots
BEGIN
  SELECT RAISE(FAIL, 'source_snapshots is append-only: deletions are prohibited');
END;
```

Similar triggers guard `source_fetch_log`.

### Versioning Rules & Hash Semantics

- **Snapshot ID**: Retains the existing formula `sha256:` + digest of `{id, url, content}` to preserve backward compatibility with existing chunk IDs and offsets.
- **Content Hash**: `sha256:` + SHA-256 of whitespace-normalized cleaned text (`normalized_content_hash(content)`).
- **Unchanged Content**: If a source is re-fetched and its normalized content has not changed, the existing `snapshotId` is reused and no new database row is inserted.
- **Changed Content**: If content has changed, a new immutable snapshot row is created with an incremented version number (`v2`, `v3`, ...). The source record's `snapshotId` pointer is updated to the latest snapshot. Historical versions remain accessible and intact.
- **Full Content Retention**: Snapshots in storage are **never truncated at 24k characters**. Downstream character limits are applied only when assembling bounded LLM contexts.

---

## 6. Duplicate Detection & Retrieval Exclusion

When multiple URLs publish identical or near-identical text (common with syndication or mirror sites):

- **Traceability**: All duplicate source records are preserved in the workspace for auditing and source attribution.
- **Duplicate Pointer**: If a newly ingested source has a matching `contentHash` with an existing source:
  - A minimum threshold of 200 characters is required to prevent false positives from generic boilerplates or short error pages.
  - The later source is marked with `duplicateOf = canonical_source_id`.
  - Duplicate chains and circular references are strictly prevented.
- **Retrieval Exclusion**: The centralized helper `retrievable_sources(sources)` excludes any source where `duplicateOf` is set. Duplicates are never fed into BM25 retrieval or LLM prompt contexts, preventing redundant citations.

---

## 7. Trust Tiers

Web sources are classified into three trust tiers (documented in detail in [`docs/N3/trust-tiers.md`](trust-tiers.md)):

- **Tier A (Authoritative / Government)**: Government agencies, international organizations (e.g. WHO, FDA, NHS).
- **Tier B (Reputable Press / Industry)**: Technical publications, industry associations (e.g. Specialty Coffee Association, NCA USA).
- **Tier C (Wikis & UGC)**: Community encyclopedias, personal blogs, forums (e.g. Wikipedia).

### Rules:
- Unknown allowlisted domains default to **Tier C**.
- Domain-to-tier mappings can be overridden via `RESEARCH_DOMAIN_TIERS` in `.env`.
- Internal demo fixtures carry `origin: "self-authored-fixture"` and `trustTier: null`.

---

## 8. Crawl Error Tracking & Domain Statistics

All fetch attempts are logged to `source_fetch_log`.

`ResearchService.status()` aggregates domain-level statistics surfaced via `GET /api/workspace`:

- `recentFailures`: Last 10 crawl failures with timestamps, error codes, stages, and safe error messages.
- `domainStats`: Aggregated metrics per domain:
  - Total attempts
  - Successful fetches
  - Failures
  - Cache hits
  - Retry counts
  - HTTP status distribution
  - Error code distribution
  - Failure stage distribution

---

## 9. Corpus Validation & Audit

The corpus validator (`backend/source_audit.py`, tested in `backend/tests/test_source_audit.py`) provides programmatic verification of the entire workspace corpus:

```python
from backend.source_audit import validate_corpus

report = validate_corpus(sources, allowed_domains=allowed_domains, source_repo=source_repo)
if not report.valid:
    print(report.errors)
```

### Invariants Verified:
1. **Source Integrity**: Required fields present; content hashes match normalized text; snapshot IDs match digest formula.
2. **Domain Compliance**: Web sources belong to configured `RESEARCH_ALLOWED_DOMAINS`.
3. **Duplicate Integrity**: No circular duplicate references (`duplicateOf != id`), no duplicate chains, and `retrievable_sources()` contains no duplicate records.
4. **Quote Offset Alignment**: Every evidence chunk satisfies `source.content[startOffset:endOffset] == chunk.quote` with valid non-negative offsets.
5. **Snapshot Immutability**: Historical snapshots in SQLite match cleaned text; raw HTML sidecar files exist and match their recorded SHA-256 hashes.

---

## 11. N3.2 Hybrid Retrieval (BM25 + Vector Search)

Milestone **N3.2** extends the N3 knowledge base infrastructure with hybrid lexical and semantic retrieval:

- **Architecture & Technical Specification**: [`docs/N3/hybrid-retrieval.md`](hybrid-retrieval.md)
- **Handover Report & Developer Usage Guide**: [`docs/N3/N3.2-handover-report.md`](N3.2-handover-report.md)
- **Evaluation Smoke Test Queries (20 questions)**: [`evals/retrieval_20_questions.json`](../../evals/retrieval_20_questions.json)
- **Scaling Benchmarks & Comparison Scripts**:
  - `scripts/benchmark_vector_store.py`: Benchmark SQLite VectorStore at 1k, 10k, and 100k vectors.
  - `scripts/benchmark_retrieval_comparison.py`: Side-by-side comparison between BM25, Upstage Solar-2, and CodeFuse F2LLM.

---

## 12. N3.3 Fact-Checker & Evidence Adjudication

Milestone **N3.3** implements independent factual verification:

- **Claim Extraction & 100% Numerical Recall Guarantee**: `backend/agent/claim_extraction.py`
- **Evidence Policy & Trust Tiers Adjudication (Policy v2)**: `backend/agent/evidence_policy.py`
- **Unified Fact-Checker Service**: `backend/agent/fact_checker.py`
- **Data Contract & Schema**: [`contracts/n3-03/README.md`](../../contracts/n3-03/README.md) & [`contracts/n3-03/ClaimReport.schema.json`](../../contracts/n3-03/ClaimReport.schema.json)
- **Evaluation Dataset (40 Gold Claims & Trap Cases)**: `evals/gold_factcheck_40.json`

---

## 13. General Directory Index & Navigation

For the comprehensive index and navigation across all N3 sub-milestones (N3.1, N3.2, N3.3) and team integration guides, see:
👉 [**docs/N3/INDEX.md**](INDEX.md)


