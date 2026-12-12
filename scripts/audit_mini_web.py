"""Offline snapshot integrity/count audit. Does not certify reuse rights or model performance."""
import argparse
import json
from collections import Counter
from pathlib import Path
from scripts.build_mini_web import load_json
from backend.domains.knowledge.source_repository import normalized_content_hash


def audit(root, labels):
    manifest = load_json(root / "manifest.json")
    source_labels = load_json(labels)
    traps = set(source_labels["trap_ids"])
    real = [s for s in manifest["sources"] if s.get("origin") == "web"]
    errors, hashes = [], set()
    ids = [s["id"] for s in manifest["sources"]]
    if len(ids) != len(set(ids)):
        errors.append("duplicate_id")
    if not traps <= set(ids):
        errors.append("missing_trap_page")
    for s in real:
        computed = normalized_content_hash(s["content"])
        if computed != s["content_sha256"]:
            errors.append("content_hash_mismatch:" + s["id"])
        if computed in hashes:
            errors.append("duplicate_content:" + s["id"])
        hashes.add(computed)
        if not (root / s["raw_html_path"]).is_file():
            errors.append("missing_raw:" + s["id"])
    for s in manifest["sources"]:
        if set(s) & {"gold", "expected", "is_trap", "flagged", "trap"}:
            errors.append("oracle_in_runtime:" + s["id"])
    report = {"real_pages": len(real), "trap_pages": len(traps),
        "support_fixtures": len(ids) - len(real) - len(traps),
        "domains": dict(Counter(s["domain"] for s in real)),
        "trap_categories": dict(Counter(v["category"] for v in source_labels["cases"].values())),
        "fetch_failures": manifest.get("failures", []),
        "integrity_errors": errors, "count_and_integrity_pass": len(real) >= 45 and len(traps) >= 10 and not errors,
        "rights_review": "pending", "provider_calls": 0,
        "scope": "Snapshot corpus audit only; existing UC evals are not migrated by this command"}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(".local/mini-web"))
    parser.add_argument("--labels", type=Path, default=Path(".local/mini-web-evaluator/labels.json"))
    parser.add_argument("--output", type=Path, default=Path(".local/mini-web-evaluator/audit.json"))
    args = parser.parse_args()
    report = audit(args.root, args.labels)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "fetch_failures"}, ensure_ascii=False, indent=2))
