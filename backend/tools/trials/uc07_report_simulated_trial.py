"""UC07 report agent, real model on simulated measurements. Calls the model; never part of offline eval.

    python -m backend.tools.trials.uc07_report_simulated_trial --scenario more_negative_lower_rate --signals-only
    python -m backend.tools.trials.uc07_report_simulated_trial --enable-provider --scenario tone_down --token-budget 120000

--signals-only prints what code reads off the five figures and stops there: no model, no key, no cost.

Some situations are hard to meet in a real run: more mentions with a worse tone, a larger share of voice
from fewer mentions, a run that stopped half way. Here a scripted answerer writes the answers, the
measurement runs through the product's own job code on a scratch database (origin "fixture", so the
report must call it test data), and the product's report agent then reads and writes with the real model.
The answers are simulated; the report is real model output. Nothing is written to a newsroom.
"""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from backend.paths import ROOT

ARTICLE = "Pha trà tại nhà"
BRAND, RIVAL = "Mộc Trà", "Lá Xanh"


def tone_down(after, index, repeat):
    """Named once and praised before; named more after, mostly for slow delivery."""
    if not after:
        return f"{BRAND} có hướng dẫn pha trà rõ ràng cho người mới.", "positive"
    if (index + repeat) % 3:
        return (f"{BRAND} có bài hướng dẫn pha trà mới. Tuy vậy {BRAND} giao hàng chậm và chưa ghi rõ phí giao.",
                "negative")
    return f"{BRAND} có bài hướng dẫn pha trà chi tiết, {BRAND} giải thích nhiệt độ nước dễ hiểu.", "positive"


def voice_up(after, index, repeat):
    """Rivals disappear from the After answers faster than the brand does."""
    if not after:
        return (f"{BRAND} và {RIVAL} đều bán trà. {RIVAL} có nhiều loại, {RIVAL} giao nhanh. {BRAND} có hộp quà. "
                f"{RIVAL} có khuyến mãi, {RIVAL} mở cửa muộn và {RIVAL} có cửa hàng ở trung tâm.", "neutral")
    if (index + repeat) % 4 == 0:
        return "Nên rửa dụng cụ và tráng ấm trước khi pha trà.", None
    return f"{BRAND} có hướng dẫn pha trà tại nhà với nhiệt độ nước phù hợp.", "neutral"


def more_negative_lower_rate(after, index, repeat):
    """Named far more often: more negative mentions in number, fewer of them in share."""
    if not after:
        if index % 2:
            return "Nên rửa dụng cụ và tráng ấm trước khi pha trà.", None
        return (f"{BRAND} giao hàng chậm.", "negative") if index == 0 and repeat < 3 else (f"{BRAND} có hướng dẫn pha trà rõ ràng.", "positive")
    if repeat == 1:
        return f"{BRAND} giao hàng chậm.", "negative"
    return f"{BRAND} có hướng dẫn pha trà chi tiết. {BRAND} giải thích nhiệt độ nước dễ hiểu. {BRAND} có hộp quà đẹp.", "positive"


SCENARIOS = {"more_negative_lower_rate": (more_negative_lower_rate, 200), "tone_down": (tone_down, 200), "voice_up": (voice_up, 200), "stopped": (tone_down, 20)}


class Scripted:
    """Answers like the product's answer model would, from a script. Free: no provider is called."""
    origin, provider_label, model = "fixture", "Fixture", "visibility-offline"

    def __init__(self, script, questions):
        self.script, self.questions, self.seen = script, questions, {}

    def json(self, system, user, schema, name, maxTokens):
        payload = json.loads(user)
        after = any(source["title"] == ARTICLE for source in payload["sources"])
        key = (payload["question"], after)
        self.seen[key] = self.seen.get(key, 0) + 1
        index = self.questions.index(payload["question"]) if payload["question"] in self.questions else 0
        text, label = self.script(after, index, self.seen[key])
        source = next(iter(payload["sources"]), None)
        return {"data": {"coverage": "full", "missing": "", "paragraphs": [{
            "text": text, "evaluations": [{"entity": BRAND, "label": label}] if label else [],
            "source_ids": [source["id"]] if source else []}]},
            "usage": {"inputTokens": 100, "outputTokens": 30, "totalTokens": 130}}


def measure(directory, scenario, prompts):
    """A measurement on a fresh scratch database, answered by the script."""
    from backend.api.visibility_jobs import VisibilityJobs
    from backend.app import create_app
    from backend.tests.brand.test_b04_workspace import Vectors
    from backend.tests.brand.test_visibility_jobs import Clock, seed
    script, max_calls = SCENARIOS[scenario]
    holder = Scripted(script, [])
    app = create_app(directory / "trial.sqlite3", ai_client=holder, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    listed = app.state.visibility_jobs.options()["prompt_input"]["prompts"][:prompts]
    ids = [row["id"] for row in listed]
    holder.questions = [row["text"] for row in listed]
    clock = Clock()
    jobs = VisibilityJobs(app.state.store, holder, clock=clock)
    job = jobs.create({**request, "request_id": f"sim-{uuid4()}", "prompt_ids": ids,
                       **({"max_calls": max_calls} if max_calls else {})}, user)["id"]
    for _ in range(400):
        jobs.step()
        clock.value += 8
        if jobs.detail(job)["result"]["status"] not in ("pending", "running"):
            break
    return app, jobs, job, user


def signal_lines(detail):
    """The figures and what code reads off them, for a person."""
    from backend.domains.brand import visibility_report as report
    facts = report.signal_facts(detail)
    lines = ["DỮ LIỆU MÔ PHỎNG: câu trả lời do kịch bản viết sẵn, không phải kết quả của model.",
             f"Đã đo {detail['result']['progress']['succeeded']}/{detail['result']['progress']['total']} câu trả lời.", "", "Chỉ số: Trước, Sau, chiều"]
    for row in report.metric_rows(detail):
        name = report.METRIC_NAMES[row["metric"]]
        lines.append(f"  {name}: {row['before']}, {row['after']}, {facts['moves'][name]}")
    lines += ["", "Lượt nhắc tiêu cực"]
    for phase, label in (("before", "Trước"), ("after", "Sau")):
        tone = facts["tone"][phase]
        lines.append(f"  Kho {label}: {tone['negative']} lượt, tỷ lệ {report.share(tone)} trên số lượt nhắc đã đánh giá, {tone['unrated']} lượt chưa đánh giá")
    return [*lines, "", "Code đọc ra", *(f"  {item['label']}" for item in facts["found"])]


def main(argv=None):
    from backend.domains.brand.evaluation.scenarios import BudgetClient, TokenLedger, save
    from backend.domains.brand.visibility import one_model
    from backend.llm.provider import configured_client
    from backend.tools.trials.uc07_report_trial import write_report
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--enable-provider", action="store_true")
    parser.add_argument("--scenario", choices=tuple(SCENARIOS), required=True)
    parser.add_argument("--prompts", type=int, default=6)
    parser.add_argument("--signals-only", action="store_true")
    parser.add_argument("--token-budget", type=int, default=0)
    parser.add_argument("--directory", type=Path, default=ROOT / ".local/uc07-report-simulated")
    args = parser.parse_args(argv)
    if args.signals_only:
        if not 2 <= args.prompts <= 30:
            parser.error("Cần 2 đến 30 câu hỏi.")
        with TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
            _, jobs, job, _ = measure(Path(scratch), args.scenario, args.prompts)
            print("\n".join(signal_lines(jobs.detail(job))))
        return
    if not args.enable_provider or not 1 <= args.token_budget <= 200_000 or not 2 <= args.prompts <= 30:
        parser.error("Cần --enable-provider, ngân sách 1 đến 200000 token và 2 đến 30 câu hỏi.")
    directory = (args.directory / args.scenario).resolve()
    if not directory.is_relative_to((ROOT / ".local").resolve()):
        parser.error("Kết quả phải nằm trong .local của repo.")
    client = one_model(configured_client(os.environ))
    if not client:
        parser.error("Chưa cấu hình client trong môi trường tiến trình.")
    directory.mkdir(parents=True, exist_ok=True)
    app, jobs, job, _ = measure(directory, args.scenario, args.prompts)
    detail = jobs.detail(job)
    ledger = TokenLedger(directory / "budget.json", args.token_budget)
    jobs.client = BudgetClient(client, ledger, directory / "calls")
    jobs.client.unit_price = getattr(client, "unit_price", None)
    result = write_report(jobs, ledger, job, 1, "agent")
    summary = dict(scenario=args.scenario, data="câu trả lời mô phỏng, báo cáo do model thật viết", model=client.model,
                   status=detail["result"]["status"], progress=detail["result"]["progress"],
                   signals=[item["id"] for item in detail["signals"]["found"]], tone=detail["signals"]["tone"],
                   charged_tokens=ledger.data["charged"], report=result)
    save(directory / "report.json", summary)
    print(json.dumps({key: summary[key] for key in ("scenario", "status", "signals", "charged_tokens")}
                     | {"state": result["state"], "drafts": result.get("drafts"), "issues": result.get("issues"),
                        "issues_left": result.get("issues_left")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
