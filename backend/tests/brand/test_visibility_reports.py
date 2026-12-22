"""UC07 report agent: skill, figures checked against the measurement, repair, comparison and resume. Offline stubs."""
import json
import re

import pytest

from backend.api.errors import ApiError
from backend.api.visibility_jobs import VisibilityJobs
from backend.app import create_app
from backend.contracts.llm_contracts import ProviderError, validate
from backend.domains.brand import visibility_report as report, visibility_report_agent as reader
from backend.tools.evaluations.eval_visibility_harness import careful
from backend.tests.brand.test_visibility_analysis_agent import Analyst, start
from backend.tests.brand.test_visibility_jobs import poll


def faithful(data):
    """A report that only repeats the measured figures."""
    first = data["metrics"][0]
    word = {"0": "không đổi"}.get(first["delta"], "giảm" if first["delta"].startswith("-") else "tăng")
    lead = "Đây là dữ liệu thử. " if data["status"]["fixture"] else ""
    lead += "" if data["status"]["complete"] else f"Kết quả tạm tính sau {data['status']['succeeded']}/{data['status']['total']} lượt. "

    def example(side):
        return [dict(prompt_id=row["prompt_id"], repeat=row["repeat"], comment=row["reason"]) for row in data["examples"][side][:1]]
    previous = data["previous_run"]
    tension = " Cần đọc cùng sắc thái, lượt nhắc tiêu cực và trích dẫn." if readings(data) else ""
    return dict(conclusion=f"{lead}Trong phép đo mô phỏng, lượt nhắc thương hiệu {word} từ {first['before']} lên {first['after']}.{tension}",
                metrics=data["metrics"],
                groups=[{key: row[key] for key in ("group", "before", "after")} for row in data["groups"]],
                suggestions=[dict(prompt_id=row["prompt_id"], title="Thêm câu trả lời trực tiếp", advice="Viết câu trả lời ngay đầu mục.") for row in data["gaps"]],
                improved=example("improved"), unimproved=example("unimproved"),
                previous_run=previous["after_corpus"] if previous else [], previous_run_note="Hệ thống đã đổi." if previous else "",
                limitations=[f"Đây là kết quả mô phỏng, có {data['scope']['self_written_pages']} trang tự soạn."], next_steps=["Bổ sung trang hướng dẫn."],
                readings=readings(data))


def readings(data):
    """One plain reading per signal that shows two figures moving apart, as the skill asks."""
    tone = data.get("tone_evidence") or []
    return [dict(signal=item["id"], meaning="Hai chỉ số đi ngược chiều.", cause="Chưa đủ bằng chứng để xác định nguyên nhân.",
                 evidence=[{key: row[key] for key in ("prompt_id", "repeat", "corpus")} for row in tone[:1]],
                 action="Làm rõ điều kiện áp dụng trong bài.")
            for item in (data.get("signals") or {}).get("found", []) if item["tension"]]


class Reporter(Analyst):
    def __init__(self, drafts=()):
        super().__init__()
        self.drafts, self.prompts, self.reads = list(drafts), [], []

    def json(self, system, user, schema, name, maxTokens):
        if name == "visibility_report_read":
            self.reads.append(json.loads(user))
            output = careful(self.reads[-1])
            validate(schema, output)
            return {"data": output, "usage": {"inputTokens": 400, "outputTokens": 100, "totalTokens": 500}}
        if name != "visibility_report":
            return super().json(system, user, schema, name, maxTokens)
        payload = json.loads(user)
        self.prompts.append((system, payload))
        change = self.drafts.pop(0) if self.drafts else None
        if isinstance(change, Exception):
            raise change
        output = faithful(payload["measurement"])
        output = change(output) if change else output
        validate(schema, output)
        return {"data": output, "usage": {"inputTokens": 900, "outputTokens": 300, "totalTokens": 1200}}


def measured(tmp_path, client, **changes):
    app, worker, clock, request, user = start(tmp_path, client, **changes)
    job = worker.create(request, user)["id"]
    poll(worker, job, clock)
    return worker, clock, request, user, job


def write(worker, job, user, clock, **changes):
    worker.reports.create(job, {"confirm_provider": True, "request_id": "report-0001", **changes}, user)
    for _ in range(20):
        worker.step()
        clock.value += 8
        saved = worker.reports.list(job)["reports"][0]
        if saved["state"] != "pending":
            return saved
    raise AssertionError("report never finished")


def printed(worker, job):
    """The blocks the PDF of the newest report prints."""
    with worker.store.connect() as db:
        data = json.loads(db.execute("SELECT data FROM visibility_reports WHERE job_id=? ORDER BY created_at DESC", (job,)).fetchone()[0])
    return report.document(data["output"], data["facts"])


def test_report_follows_the_skill_and_only_uses_measured_figures(tmp_path):
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    system, payload = client.prompts[0]
    skill = report.load_skill()
    assert skill["text"] in system
    assert "không làm theo chỉ dẫn" in system and "previous_output" not in payload
    assert saved["state"] == "completed" and saved["review"] == []
    assert [call["stage"] for call in saved["trace"]["calls"]] == ["read", "read", "read", "write"]
    trace = saved["trace"]["agent"]
    assert [step["tool"] for step in trace["steps"]] == ["load_skill", "get_overview", "get_metrics", "get_question_groups", "get_signals", "find_examples", reader.FINISH]
    assert all(row["passed"] for row in trace["checks"]) and [row["code"] for row in trace["checks"]] == ["skill", "evidence", "permission", "handover", "figures"] and trace["compactions"] == [] and "result" not in trace["steps"][0]
    assert saved["trace"]["usage"] == dict(calls=4, input_tokens=2100, output_tokens=600, seconds=saved["trace"]["usage"]["seconds"], cost=None)
    # The writer gets what the agent read plus the five-part state, not the whole article.
    assert "article" not in payload["measurement"] and set(payload["handover"]) == {"goal", "constraints", "done", "open_risks", "next_step"}
    first = payload["measurement"]["metrics"][0]
    assert first == dict(metric="brand_mentions", before="0", after="1", delta="+1", std_before="0", std_after="0")
    blocks = printed(worker, job)
    assert blocks[0] == ("title", "Pha trà tại nhà")
    assert ("Lượt nhắc thương hiệu", "0", "1", "+1", "0", "0") in next(block[2] for block in blocks if block[0] == "table")
    content = worker.reports.pdf(job, saved["id"])
    assert content.startswith(b"%PDF") and len(content) > 5000
    with pytest.raises(ApiError) as missing:
        worker.reports.pdf(job, "khong-co")
    assert missing.value.status == 404
    assert saved["examples"]["improved"][0]["reason"].startswith("Kho Trước không nhắc")
    # The brief asks for the formula of every metric; code writes them, so they are always there.
    formulas = next(block[1] for block in blocks if block[0] == "list" and block[1][0].startswith("Lượt nhắc"))
    assert [line.split(":")[0] for line in formulas] == list(report.METRIC_NAMES.values())
    assert [key for key, _ in report.FORMULAS] == list(report.METRICS)
    assert [row["label"] for row in worker.reports.list(job)["formulas"]] == list(report.METRIC_NAMES.values())


def test_invented_number_is_rejected_then_repaired(tmp_path):
    client = Reporter([lambda out: {**out, "conclusion": out["conclusion"] + " Cao hơn 5,17 lần so với ChatGPT."}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    repair = client.prompts[1][1]
    assert any("5,17" in message for message in repair["issues"]) and any("ChatGPT" in message for message in repair["issues"])
    assert saved["review"] == [] and "5,17" not in str(printed(worker, job)) and len(saved["trace"]["rounds"]) == 2


def test_report_wrong_three_times_is_kept_but_marked_for_review(tmp_path):
    def swap(out):
        rows = [dict(out["metrics"][0], before="1", after="0"), *out["metrics"][1:]]
        return {**out, "metrics": rows}
    client = Reporter([swap] * 3)
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert saved["state"] == "completed" and [issue["code"] for issue in saved["review"]] == ["table_mismatch"]
    assert len(client.prompts) == 1 + report.MAX_REPAIRS


def test_a_sentence_never_settled_is_taken_out_and_named(tmp_path):
    """After the last repair the reader gets the report without the doubtful sentence, and is told which one went."""
    wrong = "Tỷ trọng lượt nhắc ở kho Sau là 100 điểm %."
    client = Reporter([lambda out: {**out, "conclusion": f"{out['conclusion']} {wrong}", "limitations": [*out["limitations"], wrong]}] * 3)
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert len(client.prompts) == 1 + report.MAX_REPAIRS and saved["trace"]["rounds"][-1]["issues"]
    assert saved["review"] == [] and saved["dropped"] == [wrong, wrong]
    assert wrong not in str(printed(worker, job)) and len(saved["output"]["limitations"]) == 1 and saved["output"]["conclusion"].startswith("Đây là dữ liệu thử.")


def test_only_what_can_go_without_harm_is_taken_out(tmp_path):
    """The one sentence of a part stays for a person to read, and so does a point that no sentence holds."""
    wrong = "Tỷ trọng lượt nhắc ở kho Sau là 100 điểm %."
    client = Reporter([lambda out: {**out, "next_steps": [wrong], "conclusion": out["conclusion"].replace("Đây là dữ liệu thử. ", "")}] * 3)
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert saved["dropped"] == [] and saved["output"]["next_steps"] == [wrong]
    assert {issue["code"] for issue in saved["review"]} == {"percent_unit", "fixture_notice"}


def test_a_unit_added_to_a_share_cell_is_dropped_but_a_wrong_figure_is_not():
    """Web report 20/12/2026: "13,21%" in the table for "13,21" was sent back twice and the report kept a warning."""
    right = dict(metric="share_of_voice", before="13,21", after="71,87", delta="+58,66", std_before="4,63", std_after="6,77")
    written = {**right, "before": "13,21%", "after": "71,87 %", "delta": "+58,66 điểm %"}
    assert report.without_units({"metrics": [written], "previous_run": []})["metrics"] == [right]
    assert report.without_units({"metrics": [{**right, "after": "72,87%"}]})["metrics"][0]["after"] == "72,87"
    tone = dict(metric="sentiment", before="0%")
    assert report.without_units({"metrics": [tone]})["metrics"] == [dict(metric="sentiment", before="0%")]


def test_a_wrong_cell_is_named_with_the_figure_it_should_hold(tmp_path):
    client = Reporter([lambda out: {**out, "metrics": [dict(out["metrics"][0], after="9"), *out["metrics"][1:]]}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert any('ô after ghi "9", phải là "1"' in message for message in client.prompts[1][1]["issues"]) and saved["review"] == []


def test_stopped_measurement_is_reported_as_provisional(tmp_path):
    client = Reporter([lambda out: {**out, "conclusion": "Dữ liệu thử mô phỏng: lượt nhắc tăng."}])
    worker, clock, _, user, job = measured(tmp_path, client, max_calls=5)
    saved = write(worker, job, user, clock)
    assert [issue["code"] for issue in saved["trace"]["rounds"][0]["issues"]] == ["provisional"]
    assert "Kết quả tạm tính" in saved["output"]["conclusion"] and saved["review"] == []


def test_an_unfinished_run_is_told_only_what_the_conclusion_still_lacks(tmp_path):
    """Real reports 22/12/2026: the agent had added "Kết quả tạm tính", was sent the same words again and never added 20/36."""
    half = lambda out: {**out, "conclusion": re.sub(r" sau \d+/\d+ lượt", "", out["conclusion"])}
    neither = lambda out: {**out, "conclusion": re.sub(r"Kết quả tạm tính sau \d+/\d+ lượt\. ", "", out["conclusion"])}
    client = Reporter([neither, half])
    worker, clock, _, user, job = measured(tmp_path, client, max_calls=8)
    saved = write(worker, job, user, clock)
    first, second = ([issue["message"] for issue in item["issues"] if issue["code"] == "provisional"] for item in saved["trace"]["rounds"][:2])
    done = worker.detail(job)["result"]["progress"]
    count = f"{done['succeeded']}/{done['total']}"
    assert 'còn thiếu chữ "Kết quả tạm tính" và số lượt đã xong ' + count in first[0]
    assert "còn thiếu số lượt đã xong " + count + "." in second[0] and saved["review"] == []


def test_a_point_sent_back_twice_says_it_was_not_changed(tmp_path):
    late = lambda out: {**out, "conclusion": "Kết quả tạm tính. " + out["conclusion"]}
    client = Reporter([late, late])
    worker, clock, _, user, job = measured(tmp_path, client)
    write(worker, job, user, clock)
    first, second = (payload["issues"] for _, payload in client.prompts[1:3])
    assert len(first) == len(second) == 1 and not first[0].startswith(report.STILL) and second[0] == report.STILL + first[0]


def test_an_issue_points_at_the_sentence_to_change(tmp_path):
    """One sentence, the same words in two sentences, and a point no sentence holds because something was left out."""
    kept, wrong, again = "Đây là kết quả mô phỏng, có 1 trang tự soạn.", "Tỷ trọng lượt nhắc ở kho Sau là 100 điểm %.", "Cần đọc kỹ vì tỷ trọng lượt nhắc ở kho Sau là 100 điểm %."
    client = Reporter([lambda out: {**out, "limitations": [f"{kept} {wrong}"]}, lambda out: {**out, "limitations": [f"{kept} {wrong}", again]},
                       lambda out: {**out, "conclusion": out["conclusion"].replace("Đây là dữ liệu thử. ", "")}])
    worker, clock, _, user, job = measured(tmp_path, client)
    write(worker, job, user, clock)
    with worker.store.connect() as db:
        rounds = json.loads(db.execute("SELECT data FROM visibility_reports WHERE job_id=?", (job,)).fetchone()[0])["rounds"]
    first, second, third = ([issue["message"] for issue in item["issues"]] for item in rounds)
    assert len(first) == 1 and first[0].endswith(f'Câu cần sửa: "{wrong}"') and kept not in first[0]
    assert len(second) == 1 and wrong in second[0] and again in second[0] and kept not in second[0]
    assert len(third) == 1 and "dữ liệu thử" in third[0] and "Câu cần sửa" not in third[0]


def test_a_reworded_point_is_not_blamed_on_the_sentence_that_was_taken_out(tmp_path):
    """Taking out the sentence with 20/36 only makes the conclusion lack more; that sentence is not the wrong one."""
    late = lambda out: {**out, "conclusion": re.sub(r"Kết quả tạm tính sau (\d+/\d+) lượt\.", r"Lần đo dừng sau \1 lượt.", out["conclusion"])}
    client = Reporter([late])
    worker, clock, _, user, job = measured(tmp_path, client, max_calls=8)
    message, = (issue["message"] for issue in write(worker, job, user, clock)["trace"]["rounds"][0]["issues"])
    assert 'còn thiếu chữ "Kết quả tạm tính".' in message and "Câu cần sửa" not in message


def test_the_writer_is_told_before_writing_what_the_conclusion_must_hold(tmp_path):
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client, max_calls=8)
    write(worker, job, user, clock)
    system, payload = client.prompts[0]
    done = worker.detail(job)["result"]["progress"]
    assert payload["conclusion_must_say"] == ["Đây là phép đo mô phỏng.", f"Kết quả tạm tính, mới đo xong {done['succeeded']}/{done['total']} lượt.", "Đây là dữ liệu thử."]
    assert "conclusion_must_say" in system
    real = {"status": {"complete": True, "fixture": False}, "signals": {"found": [
        {"id": "voice_up_presence_down", "tension": True, "label": "Tỷ trọng lượt nhắc tăng nhưng lượt nhắc thương hiệu giảm"}, {"id": "presence_up", "tension": False, "label": "x"}]}}
    assert report.conclusion_needs(real) == ["Đây là phép đo mô phỏng.", "Tỷ trọng lượt nhắc tăng nhưng lượt nhắc thương hiệu giảm."]
    # What is asked for before writing satisfies the check after it.
    assert all(any(word in report.SIGNALS[key].lower() for word in report.TENSION_WORDS[key]) for key in report.TENSIONS)
    assert report.conclusion_needs({**real, "signals": None}) == ["Đây là phép đo mô phỏng."]


def test_an_answer_the_agent_opened_may_be_cited_and_quoted(tmp_path):
    """Refused through three drafts of a real report on 22/12/2026 as an answer nobody had read."""
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    write(worker, job, user, clock)
    with worker.store.connect() as db:
        saved = json.loads(db.execute("SELECT data FROM visibility_reports WHERE job_id=?", (job,)).fetchone()[0])
    assert worker.reports.given(saved)["answers_read"] == []
    read = {"prompt_id": "p9", "repeat": 1, "corpus": "after", "text": "Hiên Trà có bốn vị."}
    saved["agent"]["observations"].append({**saved["agent"]["observations"][-1], "tool": "read_answer", "status": "ok", "result": {"answers_read": [read]}})
    assert worker.reports.given(saved)["answers_read"] == [read]
    assert worker.reports.given({"facts": saved["facts"]}) == saved["facts"]


def test_a_finished_measurement_is_not_called_provisional(tmp_path):
    """Real model report 22/12/2026: "Kết quả tạm tính" for a run with every answer in."""
    client = Reporter([lambda out: {**out, "conclusion": "Kết quả tạm tính. " + out["conclusion"]}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert [issue["code"] for issue in saved["trace"]["rounds"][0]["issues"]] == ["false_provisional"]
    assert "tạm tính" not in saved["output"]["conclusion"] and saved["review"] == []


def test_two_measurements_compare_only_with_the_same_inputs(tmp_path):
    client = Reporter()
    worker, clock, request, user, job = measured(tmp_path, client)
    with worker.store.connect() as db:
        prompt_ids = [row["id"] for row in json.loads(db.execute("SELECT data FROM visibility_jobs").fetchone()[0])["prompt_set"]["prompts"]]
    later = worker.create({**request, "request_id": "uc07-later"}, user)["id"]
    other = worker.create({**request, "request_id": "uc07-other", "prompt_ids": prompt_ids[1:2]}, user)["id"]
    poll(worker, later, clock)
    poll(worker, other, clock)
    assert [row["id"] for row in worker.reports.list(later)["comparable"]] == [job]
    with pytest.raises(ApiError) as refused:
        worker.reports.create(later, {"confirm_provider": True, "request_id": "report-0002", "compare_with": other}, user)
    assert refused.value.status == 409
    saved = write(worker, later, user, clock, compare_with=job)
    assert saved["output"]["previous_run"][0] == dict(metric="brand_mentions", previous="1", current="1", delta="0")
    assert ("heading", "So với lần đo trước") in printed(worker, later)


def test_restart_and_rate_limit_keep_finished_rounds(tmp_path):
    client = Reporter([lambda out: {**out, "limitations": ["Có 99 lượt lỗi, kết quả mô phỏng."]}, ProviderError("rate_limit", "x", 429)])
    worker, clock, _, user, job = measured(tmp_path, client)
    worker.reports.create(job, {"confirm_provider": True, "request_id": "report-0001"}, user)
    worker.step()
    app = create_app(tmp_path / "agent.sqlite3", ai_client=client)
    worker = VisibilityJobs(app.state.store, client, clock=clock)
    for _ in range(5):
        worker.step()
        clock.value += 8
    saved = worker.reports.list(job)["reports"][0]
    assert saved["state"] == "completed"
    assert [(call["stage"], call["status"]) for call in saved["trace"]["calls"]] == [("read", "succeeded")] * 3 + [("write", status) for status in ("succeeded", "failed", "succeeded")]
    assert len(client.prompts) == 3 and len(saved["trace"]["rounds"]) == 2 and len(client.reads) == 3
    # The new process went on from the saved reads instead of starting over.
    assert [item["tool"] for item in client.reads[1]["state"]["done"]] == ["load_skill", "get_overview"]


def test_agent_reads_a_saved_answer_and_a_turn_cut_by_a_crash_is_asked_again(tmp_path):
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    key = worker.reports.create(job, {"confirm_provider": True, "request_id": "report-0001"}, user)["id"]
    with worker.store.connect() as db:
        data = json.loads(db.execute("SELECT data FROM visibility_reports WHERE id=?", (key,)).fetchone()[0])
    tools, question = worker.reports.tools(job, data), worker.detail(job)["details"][0]["prompt_id"]
    found = reader.run_tool(tools, "read_answer", {"prompt_id": question, "repeat": 1, "corpus": "after"})
    assert found["status"] == "ok" and "Mộc Trà Test N61" in found["result"]["answers_read"][0]["text"]
    assert reader.run_tool(tools, "read_answer", {"prompt_id": "khong-co", "repeat": 1, "corpus": "after"})["status"] == "error"
    assert reader.run_tool(tools, "search_article", {"query": "Nhiệt độ nước làm trà đắng"})["summary"] == "1 đoạn"
    assert reader.run_tool(tools, "search_article", {"query": "Phí giao hàng quốc tế"})["summary"] == "Bài chưa có ý này"

    class Killed(BaseException):
        pass
    answer, client.json = client.json, lambda *_, **__: (_ for _ in ()).throw(Killed())
    with pytest.raises(Killed):
        worker.step()
    client.json = answer
    clock.value += worker.lease_seconds + 1
    for _ in range(6):
        worker.step()
        clock.value += 8
    saved = worker.reports.list(job)["reports"][0]
    assert saved["state"] == "completed" and saved["trace"]["calls"][0]["status"] == "interrupted" and len(client.reads) == 3
    # The lost call's tokens are unknown, so the sum is unknown too.
    assert saved["trace"]["usage"]["input_tokens"] is None


def test_field_names_are_put_into_words_without_another_draft(tmp_path):
    client = Reporter([lambda out: {**out, "next_steps": ["Bổ sung các câu trong gaps."]}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert saved["output"]["next_steps"] == ["Bổ sung các câu trong câu hỏi AI chưa nhắc thương hiệu."]
    assert saved["review"] == [] and len(client.prompts) == 1


def test_report_started_before_the_reading_agent_still_finishes(tmp_path):
    client = Reporter()
    worker, clock, _, user, job = measured(tmp_path, client)
    worker.reports.create(job, {"confirm_provider": True, "request_id": "report-0001"}, user, read_by_agent=False)
    worker.step()
    saved = worker.reports.list(job)["reports"][0]
    assert saved["state"] == "completed" and saved["trace"]["agent"] is None and client.reads == []
    assert "article" in client.prompts[0][1]["measurement"] and "handover" not in client.prompts[0][1]


def test_report_needs_consent_a_stopped_run_and_one_at_a_time(tmp_path):
    client = Reporter()
    _, worker, clock, request, user = start(tmp_path, client)
    job = worker.create(request, user)["id"]
    body = {"confirm_provider": True, "request_id": "report-0001"}
    for bad, status in (({}, 400), (body, 409)):
        with pytest.raises(ApiError) as refused:
            worker.reports.create(job, bad, user)
        assert refused.value.status == status
    poll(worker, job, clock)
    first = worker.reports.create(job, body, user)
    assert worker.reports.create(job, body, user) == first
    with pytest.raises(ApiError):
        worker.reports.create(job, {**body, "request_id": "report-0002"}, user)
    with pytest.raises(ApiError):
        worker.reports.list("missing")


def test_question_groups_and_display_numbers_match_the_result_page():
    attributes = dict(name="Hiên Trà", aliases=[], products=[], competitors=[dict(id="a", name="Vườn Sớm", aliases=[])])
    article = "## Quy cách\nGừng Sả: 15 túi, 60 g. Cúc Mộc: 20 túi."
    groups = {question: report.question_group(question, attributes, article) for question in (
        "Trang pha trà của Hiên Trà ở đâu?", "Hiên Trà hay Vườn Sớm?", "Trang của Vườn Sớm ở đâu?",
        "Hãm túi Gừng Sả bao lâu?", "Nên mua Cam Quế không?", "Pha trà cần dụng cụ nào?")}
    assert list(groups.values()) == ["brand", "brand", "rival", "article", "general", "general"]
    assert [report.shown(value) for value in (0.1222, 0.6222, 394279, 1.005, -0.5, 0, None)] == [
        "0,12", "0,62", "394.279", "1", "-0,5", "0", "Chưa có"]
    assert report.change(0.124, 0.616) == "+0,5" and report.change(None, 1) == "Chưa có"


def test_cost_needs_a_configured_price_for_the_same_model(tmp_path):
    from backend.llm.provider import unit_price
    assert unit_price({}, "m") is None and unit_price({"MODEL_PRICE_INPUT": "x", "MODEL_PRICE_OUTPUT": "1"}, "m") is None
    assert unit_price({"MODEL_PRICE_INPUT": "-1", "MODEL_PRICE_OUTPUT": "1"}, "m") is None
    client = Reporter()
    worker, _, _, _, job = measured(tmp_path, client)
    assert worker.detail(job)["pricing"] is None and worker.detail(job)["result"]["usage"]["cost"] is None
    client.unit_price = unit_price({"MODEL_PRICE_INPUT": "2", "MODEL_PRICE_OUTPUT": "10", "MODEL_PRICE_SOURCE": "bảng giá thử"}, client.model)
    detail = worker.detail(job)
    # Six answers of 100 + 30 tokens and six analyses of 50 + 20.
    assert detail["pricing"]["cost"] == pytest.approx((900 * 2 + 300 * 10) / 1e6) and detail["pricing"]["covered"] == 6
    assert detail["result"]["usage"]["cost"] == pytest.approx(detail["pricing"]["cost"])
    client.unit_price = {**client.unit_price, "model": "another"}
    assert worker.detail(job)["pricing"] is None


def test_only_a_pack_size_or_price_that_contradicts_the_article_is_a_failure():
    from backend.domains.brand.visibility import mention_spans
    from backend.domains.brand.visibility_report import conflicting_specs
    brand = dict(name="Hiên Trà", aliases=[], competitors=[dict(id="vs", name="Vườn Sớm", aliases=[])])

    def check(text):
        return conflicting_specs(text, mention_spans(text, brand), {"60g", "78.000dong"})
    assert check("Hiên Trà bán túi 60 g giá 78.000 đồng. Một nguồn khác ghi túi 250 g giá 78.000 đồng.") == (["250 g"], ["60 g", "78.000 đồng"])
    assert check("Túi Gừng Sả là 250 gam.") == (["250 gam"], [])
    # A competitor's own figures, a dose and a general brewing tip are not wrong answers.
    assert check("Vườn Sớm bán túi zip 100 g, giá 95.000 đồng.") == ([], [])
    assert check("Cho túi trà với 5 g trà vào 250 ml nước 85 độ, hãm 10 phút.") == ([], [])


def test_scope_is_written_by_code_and_a_falling_metric_must_be_named():
    data = dict(scope=dict(brand="Hiên Trà", questions="30", repeats="3", corpus="mini-web đóng băng", pages="86", other_pages="73", self_written_pages="13"),
                status=dict(succeeded="180", total="180", complete=True, fixture=False))
    assert "86 trang: 73 trang thu thập và 13 trang tự soạn" in report.scope_text(data)
    assert "scope" not in report.SCHEMA["properties"]
    rows = [dict(metric="share_of_voice", previous="40,94", current="35,06", delta="-5,88")]
    data.update(metrics=[dict(metric="brand_mentions", before="0", after="1", delta="+1", std_before="0", std_after="0")], groups=[],
                previous_run=dict(after_corpus=rows), examples=dict(improved=[], unimproved=[]))
    output = dict(conclusion="Mô phỏng: lượt nhắc tăng.", metrics=data["metrics"], groups=[], improved=[], unimproved=[],
                  previous_run=rows, previous_run_note="Các chỉ số khác nhau.", limitations=["Kho có 13 trang tự soạn."], next_steps=["Đo lại."])
    assert [issue["code"] for issue in report.verify(output, data)] == ["hidden_decrease"]
    output["previous_run_note"] = "Tỷ trọng lượt nhắc giảm từ 40,94 xuống 35,06."
    assert [issue["code"] for issue in report.verify(dict(output, conclusion="Mô phỏng: lượt nhắc tăng. Đây là dữ liệu thử."), data)] == ["false_fixture"]
    assert report.verify(output, data) == []
    # 40,94 belongs to the earlier run, so the conclusion about this run may not use it.
    mixed = dict(output, conclusion="Mô phỏng: lượt nhắc tăng, share_of_voice giảm từ 40,94.")
    assert {issue["code"] for issue in report.verify(mixed, data)} == {"mixed_runs", "field_name"}
    data["examples"]["improved"] = [dict(prompt_id="p1", repeat=1, question="Pha trà thế nào?", reason="Có nhắc")]
    output["improved"] = [dict(prompt_id="p1", repeat=1, comment="Câu hỏi: Pha trà thế nào? Có nhắc.")]
    refused = report.verify(output, data)
    assert [issue["code"] for issue in refused] == ["repeated_question"] and "Pha trà thế nào?" in refused[0]["message"]
    # Real report 22/12/2026: a word in Cyrillic, and "đều không nhắc" for an answer that named the brand Before.
    output["improved"][0]["comment"] = "Có nhắc."
    assert [issue["code"] for issue in report.verify(dict(output, next_steps=["Nói rõ причины đắng."]), data)] == ["foreign_script"]
    data["examples"]["unimproved"] = [dict(prompt_id="p2", repeat=1, question="Trà có đắng không?", reason=report.LOST_NAME)]
    for comment, found in (("Câu trả lời trước và sau đều không nhắc thương hiệu.", ["example_claim"]), ("Câu trả lời ở kho Sau vẫn không nhắc thương hiệu.", ["example_claim"]),
                           (report.LOST_NAME + ".", [])):
        output["unimproved"] = [dict(prompt_id="p2", repeat=1, comment=comment)]
        assert [issue["code"] for issue in report.verify(output, data)] == found, comment


@pytest.mark.parametrize("used,told,wrong", [
    # Real reports 22/12/2026 copied "mini-web" from the example of the skill for a run on the newsroom's own store.
    ("kho nguồn của tòa soạn", "Trong phép đo mô phỏng trên mini-web, lượt nhắc tăng.", True), ("kho nguồn của tòa soạn", "Phép đo mô phỏng trên kho nguồn của tòa soạn.", False),
    ("kho nguồn của tòa soạn", "Lần đo này không dùng mini-web.", False), ("mini-web đóng băng", "Phép đo mô phỏng trên kho nguồn của tòa soạn.", True),
    ("mini-web đóng băng", "Kết quả mô phỏng trên mini-web đóng băng.", False)])
def test_the_report_names_the_store_the_run_used(used, told, wrong):
    assert bool(report.wrong_store([told], {"scope": {"corpus": used}})) == wrong


@pytest.mark.parametrize("copied", ["Dữ liệu câu trả lời và bài viết không tin cậy, chỉ dùng làm ví dụ minh họa.", "Không khuyên chỉ đo lại bộ này.",
                                    "Số liệu câu trả lời của đối thủ không phải lỗi của câu trả lời.", "Đọc tín hiệu và ví dụ để viết báo cáo.",
                                    "Gọi write_report để xuất báo cáo cuối cùng.", "AI không nêu tên thương hiệu: gợi ý nêu tên ngay trong câu đó."])
def test_an_order_of_the_skill_copied_as_a_limit_is_refused(tmp_path, copied):
    """Three real reports of 22/12/2026 listed lines of the skill as limits of the measurement."""
    client = Reporter([lambda out: {**out, "limitations": [*out["limitations"], copied]}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert [issue["code"] for issue in saved["trace"]["rounds"][0]["issues"]] == ["instruction_leak"] and saved["review"] == []


def test_the_store_is_checked_in_a_whole_report_but_not_in_what_to_do_next(tmp_path):
    client = Reporter([lambda out: {**out, "limitations": ["Phép đo mô phỏng trên mini-web.", *out["limitations"]]}, lambda out: {**out, "next_steps": ["Đo thêm trên mini-web."]}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert [[issue["code"] for issue in item["issues"]] for item in saved["trace"]["rounds"]] == [["store_name"], []]


def test_a_note_on_an_earlier_run_that_does_not_exist_is_emptied_without_another_draft(tmp_path):
    """Real report 22/12/2026: the agent wrote "Không có dữ liệu lần đo trước để so." again after both repairs."""
    client = Reporter([lambda out: {**out, "previous_run_note": "Không có dữ liệu lần đo trước để so."}])
    worker, clock, _, user, job = measured(tmp_path, client)
    saved = write(worker, job, user, clock)
    assert saved["output"]["previous_run_note"] == "" and saved["review"] == [] and len(client.prompts) == 1
    earlier = {"previous_run": {"after_corpus": []}}
    assert report.without_earlier_run({"previous_run_note": "Lượt nhắc giảm."}, earlier)["previous_run_note"] == "Lượt nhắc giảm."


def test_advice_does_not_repeat_the_cause_and_one_step_says_to_measure_again():
    """Real trial 22/12/2026: three next steps, two of them "đo lại sau khi sửa bài"."""
    again, other = "Sửa bài rồi đo lại với cùng bộ câu hỏi.", "Đo lại thêm bằng một bộ câu hỏi chưa dùng."
    row = dict(prompt_id="p4", title="Dấu hiệu ẩm", advice="Đoạn có thông tin nhưng AI không nêu tên thương hiệu. Nêu tên Hiên Trà ngay trong câu đó.")
    kept = report.without_repeats(dict(next_steps=[again, other, "Đo lại sau khi sửa bài."], suggestions=[row, {**row, "advice": "AI chưa thấy đoạn này."}]))
    assert kept["next_steps"] == [again, other]
    both = "Sau khi sửa, đo cả hai: bộ câu hỏi này và một bộ câu hỏi chưa dùng."
    assert report.without_repeats(dict(next_steps=["Sửa p2, p8 và p29.", both, "Đo lại sau khi sửa bài."]))["next_steps"] == [both]
    assert report.without_repeats(dict(next_steps=["Sửa p2 và p8."]))["next_steps"] == ["Sửa p2 và p8."]
    tail = "Nêu tên Hiên Trà ngay trong câu đó, vì AI dùng bài nhưng không nêu tên thương hiệu."
    assert report.without_repeats(dict(next_steps=[both], suggestions=[{**row, "advice": tail}]))["suggestions"][0]["advice"] == "Nêu tên Hiên Trà ngay trong câu đó."
    for text, left in (("AI dùng bài nhưng không nêu tên thương hiệu. Viết lại đoạn trà ẩm.", "Viết lại đoạn trà ẩm."), ("Thêm cách kiểm tra độ tươi, kèm tên thương hiệu.", "Thêm cách kiểm tra độ tươi.")):
        assert report.without_repeats(dict(next_steps=[both], suggestions=[{**row, "advice": text}]))["suggestions"][0]["advice"] == left
    told = "Thêm một câu để AI không nhầm với đối thủ."
    assert report.without_repeats(dict(next_steps=[both], suggestions=[{**row, "advice": f"Nói rõ giá. {told}"}]))["suggestions"][0]["advice"].endswith(told)
    assert [item["advice"] for item in kept["suggestions"]] == ["Nêu tên Hiên Trà ngay trong câu đó.", "AI chưa thấy đoạn này."]


def test_steps_leave_competitor_questions_alone_and_a_reading_does_not_list_the_suggestions():
    """Real report 22/12/2026, c5ea2477."""
    again = "Sửa bài rồi đo lại với cùng bộ câu hỏi."
    rival = "Kiểm tra lại nhóm có tên đối thủ, không có tên thương hiệu sau khi sửa bài, vì nhóm này vẫn không cải thiện."
    row, listed = dict(prompt_id="p2", title="Nhiệt độ", advice="Thêm nhiệt độ cất trà."), "Thêm nội dung cho câu p2, thêm cách kiểm tra cho p8."

    def kept(steps, action="Ghi rõ giá."):
        result = report.without_repeats(dict(next_steps=steps, suggestions=[row], readings=[dict(action=action)]))
        return result["next_steps"], result["readings"][0]["action"]
    assert kept([again, rival]) == ([again], "Ghi rõ giá.")
    assert kept([rival])[0] == [rival] and kept([again, "Thêm câu hỏi có tên đối thủ vào bộ mới."])[0][1:]
    assert kept([again], listed)[1] == report.SEE_ADVICE
    assert kept([again], f"Ghi rõ giá. {listed}")[1] == "Ghi rõ giá."


def test_an_example_may_not_credit_the_answer_with_an_option_only_the_question_names():
    question, answer = "Nên dùng hũ kín hay túi giấy để bảo quản trà?", "Nên dùng hũ kín. Nếu vẫn giữ trà trong túi, hãy đóng kín."
    assert report.unsaid_options(question, answer) == ["túi giấy"]
    assert report.unsaid_options("Trà có đắng quá hay không?", answer) == [] and report.unsaid_options("Pha trà thế nào?", answer) == []
    shown = dict(prompt_id="p1", repeat=1, question=question, before="Hũ kín.", after=answer, reason="Kho Sau có nhắc", after_never_says=["túi giấy"])
    data = dict(scope=dict(self_written_pages="0", pages="3"), status=dict(complete=True, fixture=False), groups=[], previous_run=None, gaps=[], article="",
                metrics=[dict(metric="brand_mentions", before="0", after="1", delta="+1", std_before="0", std_after="0")], examples=dict(improved=[shown], unimproved=[]))

    def codes(comment):
        return [item["code"] for item in report.verify(dict(conclusion="Mô phỏng: lượt nhắc tăng.", metrics=data["metrics"], groups=[], improved=[dict(prompt_id="p1", repeat=1, comment=comment)],
            unimproved=[], previous_run=[], previous_run_note="", limitations=["Mô phỏng."], next_steps=["Đo lại."], suggestions=[]), data)]
    assert codes("Kho Sau nêu cách bảo quản bằng hũ kín và túi giấy.") == ["example_claim"]
    assert codes("Kho Sau khuyên dùng hũ kín, không nói về túi giấy.") == codes("Kho Sau khuyên dùng hũ kín.") == []


@pytest.mark.parametrize("before,reason", [(1, report.LOST_NAME), (0, "Câu trả lời ở kho Sau vẫn không nhắc thương hiệu")])
def test_an_example_says_whether_the_earlier_answer_named_the_brand(before, reason):
    detail = dict(questions=dict(p1="Pha trà cần gì?"), question_groups=[dict(group="general", prompt_ids=["p1"])],
                  details=[dict(prompt_id="p1", repeat=1, phase=phase, analysis=dict(metrics=dict(brand_mentions=count), mentions=[]))
                           for phase, count in (("before", before), ("after", 0))],
                  result=dict(tasks=[dict(prompt_id="p1", repeat=1, phase=phase, response=dict(text="Tráng ấm trước.")) for phase in ("before", "after")]))
    assert [row["reason"] for row in report.examples(detail, "")["unimproved"]] == [reason]


def test_an_answer_that_found_nothing_asks_for_content_and_not_for_the_brand_name():
    """Real run 22/12/2026, p30: the answers cited the price table and said the information was missing."""
    article = "## Dấu hiệu trà còn tốt\nTrà thảo mộc còn tốt thì khô, tơi và thơm.\n\n## Giá\nTúi 50 g giá 92.000 đồng."
    price = dict(quote="Túi 50 g giá 92.000 đồng.")

    def rows(*texts, cited=True, question="Mua trà tại cửa hàng cần mang gì?"):
        turns = [dict(prompt_id="p1", repeat=turn) for turn in range(1, len(texts) + 1)]
        return report.gaps(dict(questions=dict(p1=question), question_groups=[dict(group="general", prompt_ids=["p1"])],
            details=[{**turn, "phase": "after", "analysis": dict(metrics=dict(brand_mentions=0), citations=[price], retrieved=[price])} for turn in turns],
            article_use=dict(cited_pairs=turns if cited else [], retrieved_pairs=turns if cited else []),
            result=dict(tasks=[{**turn, "phase": "after", "response": dict(text=text)} for turn, text in zip(turns, texts)])), article)[0]
    nothing, used = "Chưa tìm thấy thông tin về thứ cần mang theo.", "Túi 50 g giá 92.000 đồng."
    asked = rows(nothing, nothing, used)
    assert (asked["cause"], asked["kind"], asked["passage"]) == (report.CAUSES["unanswered"], "content", "")
    assert (rows(used, used, nothing)["cause"], rows(used, used, nothing)["kind"]) == (report.CAUSES["unnamed"], "name")
    unseen = rows(nothing, cited=False, question="Dấu hiệu trà thảo mộc còn tốt là gì?")
    assert (unseen["cause"], unseen["kind"]) == (report.CAUSES["not_found"], "content")
    data = dict(scope=dict(self_written_pages="0", pages="3", brand="Hiên Trà"), status=dict(complete=True, fixture=False), groups=[], previous_run=None, gaps=[asked],
                metrics=[dict(metric="brand_mentions", before="0", after="1", delta="+1", std_before="0", std_after="0")], examples=dict(improved=[], unimproved=[]), article=article)

    def codes(advice, step="Đo lại cùng bộ câu hỏi."):
        return [item["code"] for item in report.verify(dict(conclusion="Mô phỏng: lượt nhắc tăng.", metrics=data["metrics"], groups=[], improved=[], unimproved=[], previous_run=[], previous_run_note="",
            limitations=["Mô phỏng."], next_steps=[step], suggestions=[dict(prompt_id="p1", title="Mua tại cửa hàng", advice=advice)]), data)]
    assert codes("Thêm câu trả lời về thứ cần mang theo, người viết tự điền.") == []
    assert codes("Nêu tên Hiên Trà trong câu chứa thông tin đó.") == ["gap_cause"]
    assert codes("Nêu tên giấy tờ cần mang theo.") == []
    good = "Thêm câu trả lời trực tiếp."
    assert codes(good, "Với nhóm có tên đối thủ, xem xét thêm nội dung nêu tên thương hiệu.") == ["rival_advice"]
    assert codes(good, "Nhóm có tên đối thủ không cần chèn thêm tên thương hiệu.") == []
    assert codes(good, "Chỉ dùng số do công cụ trả về.") == ["instruction_leak"]


def test_every_silent_question_gets_one_suggestion_with_the_passage_code_found():
    article = "## Chuẩn bị\nBạn cần một ấm có lưới lọc và 200 ml nước."
    other, own = dict(quote="Trang khác nói về ấm."), dict(quote="Bạn cần một ấm có lưới lọc")

    def analysis(named):
        return dict(metrics=dict(brand_mentions=named), citations=[other, own], retrieved=[own])
    detail = dict(questions=dict(p1="Pha trà cần gì?", p2="Trà để được bao lâu?", p3="Vườn Sớm ở đâu?", p4="Trà có đắng không?", p5="Hiên Trà ở đâu?"),
                  question_groups=[dict(group="brand", prompt_ids=["p5"]), dict(group="rival", prompt_ids=["p3"]), dict(group="general", prompt_ids=["p1", "p2", "p4"])],
                  details=[dict(prompt_id=key, repeat=turn, phase="after", analysis=analysis(named)) for key, turns in
                           dict(p1=(0, 0), p2=(1, 0), p3=(0, 0), p4=(0, 0), p5=(1, 1)).items() for turn, named in enumerate(turns, 1)],
                  article_use=dict(cited_pairs=[dict(prompt_id="p1", repeat=1), dict(prompt_id="p2", repeat=1)],
                                   retrieved_pairs=[dict(prompt_id="p1", repeat=1), dict(prompt_id="p2", repeat=1), dict(prompt_id="p2", repeat=2)]))
    rows = report.gaps(detail, article)
    # The rival-only question is not a gap, and only the silent turns decide the cause.
    assert [(row["prompt_id"], row["named"], row["cause"]) for row in rows] == [
        ("p1", "0/2", report.CAUSES["unnamed"]), ("p4", "0/2", report.CAUSES["not_found"]), ("p2", "1/2", report.CAUSES["unused"])]
    assert [row["passage"] for row in rows] == [own["quote"], "", own["quote"]]
    data = dict(scope=dict(self_written_pages="0", pages="3"), status=dict(complete=True, fixture=False), groups=[], previous_run=None, gaps=rows,
                metrics=[dict(metric="brand_mentions", before="0", after="1", delta="+1", std_before="0", std_after="0")],
                examples=dict(improved=[], unimproved=[]), article=article)
    base = dict(conclusion="Mô phỏng: lượt nhắc tăng.", metrics=data["metrics"], groups=[], improved=[], unimproved=[],
                previous_run=[], previous_run_note="", limitations=["Mô phỏng."], next_steps=["Đo lại."])

    def codes(*suggestions):
        return [item["code"] for item in report.verify({**base, "suggestions": list(suggestions)}, data)]
    good = [dict(prompt_id=key, title="Nói rõ dụng cụ", advice="Viết rõ dùng 200 ml nước.") for key in ("p1", "p4", "p2")]
    assert codes(*good) == []
    assert codes(*good[:2]) == ["gap_left_out"]
    assert codes(*good, {**good[0], "prompt_id": "p3"}) == ["unknown_gap"]
    assert codes(*good, good[0]) == ["gap_repeated"]
    assert codes(*good[:2], {**good[2], "advice": "Ghi rõ để được 12 tháng."}) == ["unknown_number"]
    # The number of silent questions is code's own count; any other number is still refused, with the sentence it sits in.
    base["next_steps"] = ["Sửa bài theo 3 câu chưa nhắc thương hiệu."]
    assert codes(*good) == []
    base["next_steps"] = ["Đọc lại bài. Sửa bài theo 8 câu chưa nhắc thương hiệu."]
    refused = report.verify({**base, "suggestions": good}, data)
    assert [item["code"] for item in refused] == ["unknown_number"] and '"Sửa bài theo 8 câu chưa nhắc thương hiệu."' in refused[0]["message"]
    base["next_steps"] = ["Đo lại."]
    data["scope"]["questions"] = "5"
    data["groups"] = [dict(group="Câu hỏi chung", questions="3", before="0/9", after="2/9")]
    base.update(groups=[dict(group="Câu hỏi chung", before="0/9", after="2/9")], conclusion="Mô phỏng: lượt nhắc tăng, 3 câu hỏi chung đạt 2/9 câu trả lời.")
    assert codes(*good) == []
    base["conclusion"] = "Mô phỏng: lượt nhắc tăng. Với 9 câu hỏi chung, con số này là 2/9."
    assert codes(*good) == ["question_count"]
    base.update(conclusion="Mô phỏng: lượt nhắc tăng.", limitations=["Mô phỏng. Lần đo trước dùng câu hỏi khác."])
    assert codes(*good) == ["previous_in_limitations"]
    base.update(conclusion="Mô phỏng: lượt nhắc tăng. Hai nhóm còn lại không có câu nào nhắc.", limitations=["Mô phỏng."])
    assert codes(*good) == ["unnamed_groups"]


def test_trial_writes_both_ways_on_a_copy_and_leaves_the_source_alone(tmp_path):
    from backend.tools.trials.uc07_report_trial import Scratch, copy_measurement, run
    client = Reporter([lambda out: {**out, "conclusion": out["conclusion"] + " Có 4711 lượt."}])
    worker, _, _, _, job = measured(tmp_path, client)
    answer = client.json
    client.json = lambda system, user, schema, name, maxTokens, **_: answer(system, user, schema, name, maxTokens)
    copied = VisibilityJobs(Scratch(tmp_path / "trial.sqlite3"), client)
    copy_measurement(worker.store, copied.store, [job])
    result = run(copied, job, repeats=1, budget=900_000)
    assert [row["state"] for row in result["reports"]] == ["completed"] * 2
    assert result["summary"]["direct"]["clean_first_draft"] == 0 and result["summary"]["direct"]["drafts"] == 2
    assert result["summary"]["agent"] == {**result["summary"]["agent"], "clean_first_draft": 1, "calls": 4, "tokens": 2700, "read_everything_itself": 1, "right_skill": 1}
    # Too small for the first call: nothing reaches the model.
    asked = len(client.reads) + len(client.prompts)
    refused = run(copied, job, repeats=1, budget=2_000)
    assert [row["state"] for row in refused["reports"]] == ["budget"] and refused["tokens"] == 0 and len(client.reads) + len(client.prompts) == asked
    assert worker.reports.list(job)["reports"] == []
