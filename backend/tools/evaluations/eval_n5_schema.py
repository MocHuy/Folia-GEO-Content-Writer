"""Reproducible UC-06 fixture evaluation; never loads .env or calls a provider."""
import copy
import json

from backend.domains.publishing.schema import build, generate, script


def run():
    article = {
        "title": "Cách pha trà \"dịu\"", "excerpt": "Hướng dẫn mẫu.",
        "contentHash": "fixture-hash", "createdAt": "2026-11-01T00:00:00Z",
        "contentModifiedAt": "2026-11-02T00:00:00Z",
        "content": [
            {"heading": "Chuẩn bị", "paragraphs": ["Rửa bình."]},
            {"heading": "Pha trà", "paragraphs": ["Thêm trà và nước."]},
            {"heading": "Dùng bình nào?", "paragraphs": ["Bình sạch & không chứa </script>."]},
        ],
    }
    brand = {"name": "Thương hiệu mẫu", "schemaProfile": {
        "author": {"@type": "Person", "name": "Tác giả mẫu"},
        "publisher": {"@type": "Organization", "name": "Thương hiệu mẫu"},
    }}
    rows = []

    def unsupported_fields(actual, expected):
        # Count extra keys or differing leaf values against the canonical fixture.
        if isinstance(actual, dict) and isinstance(expected, dict):
            return sum(1 if key not in expected else unsupported_fields(value, expected[key])
                       for key, value in actual.items())
        if isinstance(actual, list) and isinstance(expected, list):
            return sum(1 if index >= len(expected) else unsupported_fields(value, expected[index])
                       for index, value in enumerate(actual))
        return int(actual != expected)

    def record(name, result, passed, description, source=None):
        unsupported = (unsupported_fields(result["jsonld"], build(source or article, brand))
                       if result["valid"] else None)
        rows.append({"case": name, "passed": bool(passed), "valid": result["valid"],
                     "unsupportedFields": unsupported,
                     "repairs": max(0, len(result["attempts"]) - 1),
                     "errors": result["errors"], "jsonld": result["jsonld"], "check": description})

    faq = copy.deepcopy(article)
    faq["faq"] = [{"question": "Dùng bình nào?", "answer": "Bình sạch & không chứa </script>."}]
    result = generate(faq, brand, "fixture-revision")
    graph = result["jsonld"]["@graph"]
    question = graph[2]["mainEntity"][0]
    record("faq_verbatim", result, result["valid"] and question["name"] == faq["faq"][0]["question"]
           and question["acceptedAnswer"]["text"] == faq["faq"][0]["answer"], "FAQ khớp nguyên văn", faq)
    encoded = script(result["jsonld"])
    record("special_characters", result, encoded.count("</script>") == 1
           and json.loads(encoded[len('<script type="application/ld+json">'):-len('</script>')]) == result["jsonld"],
           "JSON round-trip và escape HTML", faq)

    howto = copy.deepcopy(article)
    howto["steps"] = [{"name": "Chuẩn bị", "text": "Rửa bình."},
                       {"name": "Pha trà", "text": "Thêm trà và nước."}]
    result = generate(howto, brand, "fixture-revision")
    steps = result["jsonld"]["@graph"][2]["step"]
    record("howto_order", result, result["valid"] and [s["text"] for s in steps] == [s["text"] for s in howto["steps"]]
           and [s["position"] for s in steps] == [1, 2], "Bước thật đúng thứ tự", howto)

    result = generate(article, brand, "fixture-revision")
    record("no_faq_or_steps", result, result["valid"] and [v["@type"] for v in result["jsonld"]["@graph"]]
           == ["Article", "Organization"], "Không sinh FAQPage hoặc HowTo")

    invalid = build(article, brand)
    invalid["@graph"][0]["aggregateRating"] = {"ratingValue": 5}
    result = generate(article, brand, "fixture-revision", candidate=invalid, repair=None)
    record("invented_rating_rejected", result, not result["valid"] and bool(result["errors"]),
           "Từ chối rating không nguồn")
    result = generate(article, brand, "fixture-revision", candidate=invalid)
    record("invented_rating_repaired", result, result["valid"] and result["jsonld"] == build(article, brand)
           and len(result["attempts"]) == 2, "Sửa theo nguồn, không giữ rating")

    result = generate(article, {"name": "Thương hiệu mẫu"}, "fixture-revision", repair=None)
    record("missing_brand", result, not result["valid"] and bool(result["errors"]), "Thiếu metadata bị chặn")
    result = generate(article, brand, "fixture-revision", candidate="{bad", repair=lambda *_: {"review": 5})
    record("repair_limit", result, not result["valid"] and len(result["attempts"]) == 3,
           "Từ chối sau tối đa hai lần sửa")
    changed = copy.deepcopy(article)
    changed["contentModifiedAt"] = "2026-11-03T00:00:00Z"
    result = generate(changed, brand, "fixture-revision-2")
    record("modified_date", result, result["valid"] and result["jsonld"]["@graph"][0]["dateModified"]
           == changed["contentModifiedAt"], "dateModified lấy từ nguồn", changed)
    positive = [r for r in rows if r["case"] in {"faq_verbatim", "special_characters", "howto_order",
                "no_faq_or_steps", "invented_rating_repaired", "modified_date"}]
    return {"label": "Deterministic fixtures only; not live model evaluation", "networkCalls": 0,
            "cases": rows, "passed": sum(r["passed"] for r in rows), "total": len(rows),
            "validExpectedCases": sum(r["valid"] for r in positive), "expectedValidCases": len(positive),
            "unsupportedFieldsInAcceptedOutputs": sum(r["unsupportedFields"] or 0 for r in rows),
            "comparison": "canonical fixture subset; same build logic as validator, not independent model evaluation",
            "maxRepairsObserved": max(r["repairs"] for r in rows)}


def main():
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="Write a standalone HTML report")
    args = parser.parse_args()
    report = run()
    if args.html:
        from backend.tools.evaluations.eval_n5_schema_html import render
        args.html.parent.mkdir(parents=True, exist_ok=True)
        args.html.write_text(render(report), encoding="utf-8")
        print(args.html.resolve())
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] == report["total"] and report["unsupportedFieldsInAcceptedOutputs"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
