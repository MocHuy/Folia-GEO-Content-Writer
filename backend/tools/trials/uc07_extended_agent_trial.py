"""The UC07 analysis agent on the 15 extended answers. Calls the model; never part of offline eval.

    python -m backend.tools.trials.uc07_extended_agent_trial --enable-provider --token-budget 60000

The code's counter is scored offline by `npm run eval` (visibilityMentionsExtended). This trial asks
the product's analysis agent, with its checks and repairs, about the same answers, so the two can be
told apart: the agent's sentiment, and its final count, after it may set uncertain mentions aside.
"""
import argparse
import json
import os
from pathlib import Path

from backend.domains.brand.evaluation.scenarios import BudgetClient, TokenLedger, save
from backend.domains.brand.visibility import analyze
from backend.domains.brand.visibility_analysis import analyse_saved
from backend.paths import ROOT

DATASET = ROOT / "evals/brand/uc-07-mentions-extended.json"
# The 50-answer set has one brand and only a count: it shows whether the agent sets aside real typos.
LABELLED = ROOT / "evals/brand/uc-07-mentions.json"


def cases_of(dataset):
    if "cases" in dataset and "brands" in dataset:
        return [(case, dataset["brands"][case["brand"]]) for case in dataset["cases"]]
    return [({"id": case["id"], "group": case["group"], "text": case["text"], "brand_mentions": case["expected"],
              "sentiment": None}, dataset["brand"]) for case in dataset["cases"]]


def brand_of(attributes):
    return {"attributes": {**attributes, "website_domains": []}, "confirmed_absent": []}


def run(client, directory, path=DATASET):
    dataset = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for case, attributes in cases_of(dataset):
        brand = brand_of(attributes)
        artifact = analyze([{"text": case["text"], "source_ids": [], "evaluations": []}], [], brand)
        counted = sum(m["entity"] == "brand" for m in artifact["analysis"]["mentions"])
        row = dict(id=case["id"], group=case["group"], expected_mentions=case["brand_mentions"], counted=counted,
                   expected_sentiment=case["sentiment"])
        if artifact["analysis"]["mentions"]:
            result, usages = analyse_saved(client, artifact, brand)
            agent = result["analysis"]["agent"]
            own = [m["sentiment"] for m in result["analysis"]["mentions"] if m["entity"] == "brand"]
            row.update(status=agent["status"], repairs=agent["repairs"], sentiment=own[0] if own else None,
                       final_mentions=len(own), set_aside=[item["quote"] for item in agent.get("set_aside", [])],
                       tokens=sum((u or {}).get("totalTokens", (u or {}).get("total_tokens", 0)) or 0 for u in usages))
        else:
            row.update(status="not_asked", repairs=0, sentiment=None, final_mentions=0, set_aside=[], tokens=0)
        rows.append(row)
        save(directory / "rows.json", rows)
    scored = [r for r in rows if r["expected_sentiment"] in ("positive", "neutral", "negative") and r["final_mentions"]]
    return dict(rows=rows, code_count_correct=sum(r["counted"] == r["expected_mentions"] for r in rows),
                final_count_correct=sum(r["final_mentions"] == r["expected_mentions"] for r in rows), cases=len(rows), sentiment_correct=sum(r["sentiment"] == r["expected_sentiment"] for r in scored),
                sentiment_scored=len(scored), verified=sum(r["status"] == "verified" for r in rows),
                asked=sum(r["status"] != "not_asked" for r in rows))


def main(argv=None):
    from backend.domains.brand.visibility import one_model
    from backend.llm.provider import configured_client
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enable-provider", action="store_true")
    parser.add_argument("--token-budget", type=int, required=True)
    parser.add_argument("--directory", type=Path, default=ROOT / ".local/uc07-extended-agent")
    parser.add_argument("--labelled-50", action="store_true", help="Dùng bộ 50 câu uc-07-mentions.json.")
    args = parser.parse_args(argv)
    if not args.enable_provider or not 1 <= args.token_budget <= 100_000:
        parser.error("Cần --enable-provider và ngân sách 1-100000 token.")
    directory = args.directory.resolve()
    if not directory.is_relative_to((ROOT / ".local").resolve()):
        parser.error("Kết quả phải nằm trong .local của repo.")
    client = one_model(configured_client(os.environ))
    if not client:
        parser.error("Chưa cấu hình client trong môi trường tiến trình.")
    ledger = TokenLedger(directory / "budget.json", args.token_budget)
    report = run(BudgetClient(client, ledger, directory / "calls"), directory, LABELLED if args.labelled_50 else DATASET)
    report.update(model=client.model, charged_tokens=ledger.data["charged"])
    save(directory / "report.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
