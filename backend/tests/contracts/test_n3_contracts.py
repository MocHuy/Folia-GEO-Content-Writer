"""Offline contract tests for N3.1 JSON schemas and examples."""

from backend.paths import ROOT as PROJECT_ROOT

import hashlib
import json
import re
import unicodedata
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = PROJECT_ROOT
CONTRACTS = ROOT / "backend/assets/contracts" / "n3-01"
EXAMPLES = CONTRACTS / "examples"


SCHEMA_BY_PREFIX = {
    "source-record": "SourceRecord.schema.json",
    "source-snapshot": "SourceSnapshot.schema.json",
    "evidence-chunk": "EvidenceChunk.schema.json",
    "fetch-attempt": "FetchAttempt.schema.json",
}


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def validator_for(name: str) -> Draft202012Validator:
    schema = load_json(CONTRACTS / name)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def test_all_contract_schemas_are_valid_json_schema():
    for schema_path in CONTRACTS.glob("*.schema.json"):
        validator_for(schema_path.name)


def test_all_examples_validate_against_their_contract():
    validators = {name: validator_for(name) for name in SCHEMA_BY_PREFIX.values()}
    for example_path in EXAMPLES.glob("*.json"):
        prefix = next(
            prefix for prefix in SCHEMA_BY_PREFIX if example_path.name.startswith(prefix)
        )
        errors = sorted(
            validators[SCHEMA_BY_PREFIX[prefix]].iter_errors(load_json(example_path)),
            key=lambda error: list(error.path),
        )
        assert not errors, "\n".join(
            f"{example_path.name}: {'/'.join(map(str, error.path))}: {error.message}"
            for error in errors
        )


def normalized_content_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()
    return "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def test_source_record_content_hashes_match_examples():
    for name in ("source-record-web.json", "source-record-duplicate.json", "source-record-fixture.json"):
        record = load_json(EXAMPLES / name)
        assert record["contentHash"] == normalized_content_hash(record["content"])


def test_duplicate_example_preserves_metadata_but_shares_content_hash():
    canonical = load_json(EXAMPLES / "source-record-web.json")
    duplicate = load_json(EXAMPLES / "source-record-duplicate.json")
    assert duplicate["duplicateOf"] == canonical["id"]
    assert duplicate["contentHash"] == canonical["contentHash"]
    assert duplicate["id"] != canonical["id"]


def test_evidence_chunk_offsets_reconstruct_quote():
    snapshot = load_json(EXAMPLES / "source-snapshot.json")
    chunk = load_json(EXAMPLES / "evidence-chunk.json")
    assert chunk["snapshotId"] == snapshot["snapshotId"]
    assert chunk["sourceId"] == snapshot["sourceId"]
    assert snapshot["content"][chunk["start"] : chunk["end"]] == chunk["quote"]
    assert chunk["id"] == f"{chunk['snapshotId']}:c2"


def test_snapshot_content_is_not_truncated_and_counts_are_present():
    snapshot = load_json(EXAMPLES / "source-snapshot.json")
    assert snapshot["charCount"] == len(snapshot["content"])
    assert len(snapshot["content"]) > 0
    assert set(snapshot["rawCounts"]) >= {"tables", "headings", "lists"}
    assert set(snapshot["extractedCounts"]) >= {"tables", "headings", "lists"}
    assert snapshot["extractionWarnings"] == []
    extraction = snapshot.get("extraction")
    assert extraction is not None
    assert extraction["usedMainContent"] is True
    assert extraction["textRatio"] > 0
    assert extraction["lossWarnings"] == []


def test_fetch_failure_is_recorded_with_retry_metadata():
    failure = load_json(EXAMPLES / "fetch-attempt-failure.json")
    assert failure["outcome"] == "failure"
    assert failure["retryable"] is True
    assert failure["failureStage"] == "fetch"
    assert failure["httpStatus"] == 503
    assert failure["contentHash"] is None


def test_fetch_cache_hit_is_recorded():
    cache_hit = load_json(EXAMPLES / "fetch-attempt-cache-hit.json")
    assert cache_hit["outcome"] == "cache-hit"
    assert cache_hit["failureStage"] == "cache"
    assert cache_hit["cacheHit"] is True
    assert cache_hit["snapshotId"] is not None
