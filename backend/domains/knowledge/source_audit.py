"""Corpus validator for Folio workspace sources and evidence chunks (N3.1).

Validates stored sources, deduplication integrity, snapshot consistency,
quote offset alignment, and domain compliance.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from backend.domains.knowledge.source_retrieval import retrievable_sources, snapshot
from backend.domains.knowledge.research_fetch import permitted_url
from backend.domains.knowledge.source_repository import compute_snapshot_id, normalized_content_hash, verify_raw_html


class CorpusAuditReport:
    """Structured report returned by validate_corpus."""

    def __init__(self) -> None:
        self.valid: bool = True
        self.source_count: int = 0
        self.retrievable_count: int = 0
        self.duplicate_count: int = 0
        self.chunk_count: int = 0
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.checks: dict[str, dict[str, Any]] = {
            "source_integrity": {"passed": True, "count": 0, "failures": []},
            "content_hashes": {"passed": True, "count": 0, "failures": []},
            "snapshot_ids": {"passed": True, "count": 0, "failures": []},
            "domain_compliance": {"passed": True, "count": 0, "failures": []},
            "duplicate_integrity": {"passed": True, "count": 0, "failures": []},
            "quote_offsets": {"passed": True, "count": 0, "failures": []},
            "db_immutability": {"passed": True, "count": 0, "failures": []},
        }

    def add_error(self, check: str, message: str) -> None:
        self.valid = False
        self.errors.append(message)
        if check in self.checks:
            self.checks[check]["passed"] = False
            self.checks[check]["failures"].append(message)

    def add_warning(self, check: str, message: str) -> None:
        self.warnings.append(message)
        if check in self.checks:
            self.checks[check]["failures"].append(f"WARNING: {message}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "sourceCount": self.source_count,
            "retrievableCount": self.retrievable_count,
            "duplicateCount": self.duplicate_count,
            "chunkCount": self.chunk_count,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checks": self.checks,
        }


def validate_corpus(
    sources: list[Any],
    *,
    chunks: Optional[list[dict[str, Any]]] = None,
    allowed_domains: Optional[Iterable[str]] = None,
    source_repo: Optional[Any] = None,
) -> CorpusAuditReport:
    """Validate a list of sources and optional evidence chunks against N3.1 invariants."""
    report = CorpusAuditReport()
    report.source_count = len(sources)

    retrievable = retrievable_sources(sources)
    report.retrievable_count = len(retrievable)
    report.duplicate_count = len(sources) - len(retrievable)

    sources_by_id: dict[str, dict[str, Any]] = {}
    allowed_domains_set = set(allowed_domains) if allowed_domains is not None else None

    # Step 1: Basic source fields, content hashes, snapshot IDs, domain compliance
    for raw_src in sources:
        s = dict(raw_src)
        sid = s.get("id")
        if not sid:
            report.add_error("source_integrity", "Source is missing required 'id' field")
            continue
        if sid in sources_by_id:
            report.add_error("source_integrity", f"Duplicate source ID in corpus: {sid}")
        sources_by_id[sid] = s

        content = s.get("content") or ""
        report.checks["source_integrity"]["count"] += 1

        # Check contentHash
        declared_hash = s.get("contentHash")
        if declared_hash:
            computed_hash = normalized_content_hash(content)
            report.checks["content_hashes"]["count"] += 1
            if declared_hash != computed_hash:
                report.add_error(
                    "content_hashes",
                    f"Source {sid} contentHash mismatch: declared {declared_hash} != computed {computed_hash}",
                )

        # Check snapshotId
        declared_snap_id = s.get("snapshotId")
        if declared_snap_id:
            computed_snap_id = compute_snapshot_id(
                source_id=sid,
                original_url=s.get("originalUrl"),
                content=content,
            )
            report.checks["snapshot_ids"]["count"] += 1
            if declared_snap_id != computed_snap_id:
                report.add_error(
                    "snapshot_ids",
                    f"Source {sid} snapshotId mismatch: declared {declared_snap_id} != computed {computed_snap_id}",
                )

        # Domain compliance for web sources
        if allowed_domains_set is not None and s.get("origin") == "web":
            url = s.get("originalUrl") or ""
            domain = s.get("domain") or ""
            report.checks["domain_compliance"]["count"] += 1
            is_permitted = False
            if url:
                try:
                    permitted_url(url, allowed_domains_set)
                    is_permitted = True
                except Exception:
                    is_permitted = False
            elif domain and domain in allowed_domains_set:
                is_permitted = True

            if not is_permitted:
                report.add_error(
                    "domain_compliance",
                    f"Source {sid} URL/domain '{url or domain}' is not in allowed domains list",
                )

    # Step 2: Duplicate detection invariants
    report.checks["duplicate_integrity"]["count"] = len(sources)
    for sid, s in sources_by_id.items():
        dup_of = s.get("duplicateOf")
        if dup_of:
            if dup_of == sid:
                report.add_error(
                    "duplicate_integrity",
                    f"Source {sid} has circular duplicateOf referencing itself",
                )
            elif dup_of not in sources_by_id:
                report.add_error(
                    "duplicate_integrity",
                    f"Source {sid} duplicateOf '{dup_of}' does not exist in corpus",
                )
            else:
                canonical = sources_by_id[dup_of]
                if canonical.get("duplicateOf"):
                    report.add_error(
                        "duplicate_integrity",
                        f"Duplicate chain detected: {sid} -> {dup_of} -> {canonical['duplicateOf']}",
                    )

    # Verify retrievable_sources helper does not yield any duplicateOf
    for r in retrievable:
        r_data = dict(r)
        if r_data.get("duplicateOf"):
            report.add_error(
                "duplicate_integrity",
                f"retrievable_sources yielded source {r_data.get('id')} with duplicateOf={r_data.get('duplicateOf')}",
            )

    # Step 3: Chunk quote exact offset match and resolvability
    if chunks is None:
        all_chunks = []
        for s in sources:
            try:
                snap_res = snapshot(s)
            except ValueError as error:
                report.add_error('quote_offsets', str(error))
                continue
            all_chunks.extend(snap_res.get("chunks", []))
        chunks = all_chunks

    report.chunk_count = len(chunks)
    report.checks["quote_offsets"]["count"] = len(chunks)

    for chunk in chunks:
        cid = chunk.get("id")
        src_id = chunk.get("sourceId")
        if not src_id or src_id not in sources_by_id:
            report.add_error(
                "quote_offsets",
                f"Chunk {cid} references non-existent sourceId '{src_id}'",
            )
            continue

        src = sources_by_id[src_id]
        content = src.get("content") or ""
        start = chunk.get("startOffset")
        if start is None:
            start = chunk.get("start", -1)
        end = chunk.get("endOffset")
        if end is None:
            end = chunk.get("end", -1)
        quote = chunk.get("quote", "")

        if start < 0 or end > len(content) or start >= end:
            report.add_error(
                "quote_offsets",
                f"Chunk {cid} invalid offsets [{start}:{end}] for source length {len(content)}",
            )
            continue

        actual_slice = content[start:end]
        if actual_slice != quote:
            report.add_error(
                "quote_offsets",
                f"Chunk {cid} quote offset mismatch: slice {actual_slice!r} != quote {quote!r}",
            )

        # Snapshot ID alignment
        expected_snap_id = src.get("snapshotId")
        if expected_snap_id and chunk.get("snapshotId") != expected_snap_id:
            report.add_error(
                "quote_offsets",
                f"Chunk {cid} snapshotId '{chunk.get('snapshotId')}' != source snapshotId '{expected_snap_id}'",
            )

    # Step 4: Optional database snapshot immutability & raw HTML sidecar check
    if source_repo is not None:
        report.checks["db_immutability"]["count"] = len(sources)
        for sid, s in sources_by_id.items():
            snap_id = s.get("snapshotId")
            if not snap_id:
                report.add_error('db_immutability', f'Source {sid} has no persisted snapshot identity')
                continue

            try:
                db_snap = source_repo.get_snapshot(snap_id)
            except ValueError as error:
                report.add_error('db_immutability', str(error))
                continue
            if not db_snap:
                report.add_error(
                    "db_immutability",
                    f"Source {sid} snapshotId '{snap_id}' not found in database source_snapshots",
                )
            else:
                db_content = db_snap.get("content") or db_snap.get("cleanedContent")
                if s.get("content") and db_content != s["content"]:
                    report.add_error(
                        "db_immutability",
                        f"Database snapshot content for {snap_id} does not match source {sid} content",
                    )

                # Check raw HTML sidecar file if path provided
                raw_meta = db_snap.get("rawHtml") or {}
                raw_path = raw_meta.get("path") or raw_meta.get("sidecarPath")
                if raw_meta.get("storage") == "postgresql":
                    if not source_repo.store.verify_raw_html(raw_meta):
                        report.add_error("db_immutability", f"Raw HTML hash mismatch for snapshot {snap_id}")
                elif raw_meta:
                    if not verify_raw_html(raw_meta):
                        report.add_error(
                            "db_immutability",
                            f"Raw HTML sidecar hash mismatch for snapshot {snap_id} at {raw_path}",
                        )

    return report


def validate_web_corpus(sources, *, allowed_domains, source_repo=None):
    """Strict UC-02 audit: every stored web URL must have an explicit allowlist."""
    domains = tuple(allowed_domains)
    if not domains:
        raise ValueError('UC-02 audit requires a non-empty allowlist.')
    report = validate_corpus(sources, allowed_domains=domains, source_repo=source_repo)
    for source in sources:
        if source.get('origin') != 'web':
            continue
        if not source.get('originalUrl'):
            report.add_error('domain_compliance', f"Source {source.get('id')} has no URL")
        for key in ('originalUrl', 'requestedUrl', 'finalUrl'):
            if source.get(key):
                try:
                    permitted_url(source[key], domains)
                except Exception:
                    report.add_error('domain_compliance', f"Source {source.get('id')} has forbidden {key}")
    return report
