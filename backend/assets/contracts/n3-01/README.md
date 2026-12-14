# N3.1 Contracts — Source Ingestion, Snapshot & Evidence Chunk

Versioned contracts for the N3.1 milestone. JSON Schema draft 2020-12. These are
the single source of truth for what the ingestion pipeline produces and what the
rest of the system (retrieval, verification, UI) may rely on.

## Entities

| Schema | Role | Mutability |
| --- | --- | --- |
| [SourceRecord.schema.json](SourceRecord.schema.json) | One source in the workspace registry; points at its current snapshot | Mutable (pointer/metadata fields only) |
| [SourceSnapshot.schema.json](SourceSnapshot.schema.json) | Full cleaned content at a point in time | **Immutable** (INSERT-only) |
| [EvidenceChunk.schema.json](EvidenceChunk.schema.json) | Retrieval/verification unit derived from a snapshot | Immutable by construction (derived) |
| [FetchAttempt.schema.json](FetchAttempt.schema.json) | One fetch attempt (incl. retries) | Append-only |

## Hash semantics

Three hashes are used. They answer different questions — do not conflate them.

### 1. `snapshotId` — identity of a snapshot

```
snapshotId = 'sha256:' + sha256(canonical_json({'id': sourceId, 'url': originalUrl, 'content': cleanedText}))
```

- `canonical_json` = compact separators, key order as written, UTF-8 (matches the
  existing `digest()` helper in `backend/agent/retrieval.py`).
- `originalUrl` is `None` (JSON `null`) for fixtures.

Scenarios:

| Scenario | Result |
| --- | --- |
| Same URL re-fetched, content unchanged | Same `snapshotId`. The pipeline deduplicates — no new snapshot row. |
| Same URL, content changed | Different `snapshotId`. New snapshot row; `version` increments. Old snapshot retained. |
| Same content at different URLs | Different `snapshotId` (URL participates). New source row + snapshot; detected as duplicate via `contentHash` and marked `duplicateOf`. |

### 2. `contentHash` — content fingerprint for duplicate detection

```
contentHash = 'sha256:' + sha256( NFC(cleanedText) collapsed to single spaces, trimmed )
```

- Normalization: Unicode NFC, then every whitespace run (`\s+`) replaced with one
  space, then leading/trailing strip.
- Deliberately URL-independent. Two sources with identical normalized text of
  length ≥ 200 chars share a `contentHash` → the later one gets
  `duplicateOf = <earlier source id>`.
- Length threshold (200 chars) prevents false positives on short boilerplate
  (titles, taglines) that legitimately repeats across pages.

### 3. `rawHtml.sha256` — integrity of the sidecar file

Plain sha256 of the exact raw HTML bytes as fetched, prefixed `'sha256:'`. Used
to verify the sidecar in `.local/raw-snapshots/` has not drifted from what the
snapshot was built from.

## Snapshot immutability

- SQLite table `source_snapshots` is INSERT-only. Enforcement is at the database
  level: `BEFORE UPDATE` and `BEFORE DELETE` triggers raise `SQLITE_AUTH` (via
  `RAISE(ABORT, ...)`) so no code path — present or future — can mutate a stored
  snapshot.
- When a re-fetch produces a `snapshotId` already stored, nothing is inserted;
  only the source's pointer/metadata (`fetchedAt`, `fetchStats`) is refreshed.
- When content changed, a new row is inserted with `version = previous + 1`.
  History is retained in full (per team decision 3).

## Duplicate rules (deterministic)

1. Compute `contentHash` for the candidate's cleaned text.
2. Search existing sources for the same `contentHash`.
3. If a match exists **and** the cleaned text length ≥ 200 chars, set
   `duplicateOf` to the matched source's id and exclude the duplicate's content
   from retrieval (the record and its metadata are preserved).
4. Otherwise the candidate is canonical: `duplicateOf = null`.
5. `duplicateOf` always points at a **non-duplicate** — chains are impossible by
   construction (rule 3 only matches against records where `duplicateOf` is
   null is not required; matching any earlier record is safe because the
   canonical target is itself the first with that hash).

## Fetch logging

Every fetch attempt is logged as a `FetchAttempt`, including retries (they share
a `fetchCallId`, `attempt` increments) and cache hits (`cacheHit: true`,
`outcome: 'success'`). Failures are never silently discarded:
`failureStage` locates the pipeline stage, `retryable` feeds the retry decision,
and per-domain aggregation surfaces error statistics.

## Field status

- **Existing, unchanged semantics**: `id`, `title`, `content`, `originalUrl`,
  `domain`, `collection`, `updatedAt`, `fetchedAt`, `publishedAt`, `license`,
  `usageBasis`, `origin`, `snapshotId`, `security`, chunk fields
  (`id`/`start`/`end`/`quote`/`metadata`).
- **New in N3.1**: `currentSnapshotId`, `contentHash`, `duplicateOf`,
  `trustTier`, `snapshotCount`, `fetchStats` (SourceRecord); `version`,
  `capturedAt`, `rawHtml`, `rawCounts`, `extractedCounts`,
  `extractionWarnings`, `fetchCallId` (SourceSnapshot); `fetchCallId`,
  `attempt`, `outcome`, `httpStatus`, `errorCode`, `failureStage`,
  `retryable`, `durationMs`, `cacheHit` (FetchAttempt).
- **Planned, optional in 1.0.0**: `headingPath`, `paraIndex` on EvidenceChunk
  (arrive with parser upgrades in T4).

## Backward compatibility

- All N3.1 additions are additive. N4's `evidence_hash` digest is computed over
  chunk ids which remain stable: same content ⇒ same snapshotId ⇒ same chunk ids.
- `SourceRecord.content` mirrors the current snapshot's cleaned text so existing
  N1/N2 consumers reading `source.content` keep working.
- The `FIELDS` allowlist in retrieval already filters what reaches AI context;
  new fields do not leak into prompts.

## Examples

Validated examples live in [examples/](examples/), generated with the project's
real `snapshot()`/`digest()` helpers so ids, offsets and quotes are internally
consistent. `backend/tests/test_n3_contracts.py` validates every example
against its schema.
