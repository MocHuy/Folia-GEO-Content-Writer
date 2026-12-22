"""The offline harness cases pass, and they notice when a guard is taken away."""
import pytest

from backend.agent import skill_registry
from backend.domains.brand import visibility_report_agent as reader
from backend.tools.evaluations.eval_visibility_harness import context, evaluate_visibility_harness, facts, run, scripted, turn
from backend.tools.evaluations import eval_visibility_resume as resume


def failing(tmp_path):
    return {row["id"] for row in evaluate_visibility_harness(tmp_path)["cases"] if not row["passed"]}


def test_every_harness_case_passes(tmp_path):
    result = evaluate_visibility_harness(tmp_path)
    assert (result["passed"], result["total"], result["providerCalls"]) == (8, 8, 0)


@pytest.mark.parametrize("name, broken, case", [
    ("invented", lambda *_: [], "compaction-then-resume"),
    ("missing", lambda *_: [], "writes-before-reading"),
    ("compact", lambda *_: None, "compaction-then-resume"),
    ("check_prompt", lambda *_: [], "compaction-then-resume"),
    ("failed", lambda *_: [], "failing-tool"),
])
def test_a_removed_guard_fails_its_case(tmp_path, monkeypatch, name, broken, case):
    monkeypatch.setattr(reader, name, broken)
    assert case in failing(tmp_path)


def test_the_next_step_is_read_off_the_log_and_never_repeats_what_the_agent_planned():
    agent, payloads = run(context(facts()), scripted(turn(("load_skill", {"name": "visibility-report"}), ("get_overview", {}), reason="Gọi get_overview để xem tổng quan.")))
    steps = [payload["state"]["next_step"] for payload in payloads]
    assert steps[0].startswith("Chọn skill") and steps[1].startswith("Còn") and "Gọi get_overview" not in str(payloads)
    assert reader.next_step(agent, facts()) == "Viết báo cáo từ dữ liệu đã đọc."
    # The page shows the agent's own words, with the names of its tools in the reader's language.
    assert reader.trace(agent, None)["reasons"][0] == {"turn": 1, "text": "Gọi xem tổng quan để xem tổng quan."}


def test_an_answer_dropped_from_the_prompt_keeps_its_words():
    agent, _ = run(context(facts(), read_answer=lambda *_: "Hiên Trà có túi 60 g. " + "Dài thêm. " * 60), scripted(turn(("read_answer", {"prompt_id": "p1", "repeat": 1, "corpus": "after"}))))
    agent.update(phase="read", packed=len(agent["observations"]))
    held = next(item for item in reader.state(agent, facts())["done"] if item["tool"] == "read_answer")
    assert held["result"].startswith("Hiên Trà có túi 60 g.") and len(held["result"]) < 170


def test_the_run_goes_on_from_any_model_call_it_was_stopped_in(tmp_path):
    result = resume.evaluate_visibility_resume(tmp_path)
    assert (result["passed"], result["total"], result["repeatedFinishedCalls"]) == (16, 16, 0)
    assert {row["stage"] for row in result["cases"]} == {"visibility_answer", "visibility_analysis", "visibility_report_read", "visibility_report"}


def test_a_state_that_was_not_saved_is_counted_as_repeated_calls(tmp_path, monkeypatch):
    play, seen = resume.play, []

    def forgetful(path, *rest):
        """The file as it was before the first call, whenever the program opens again."""
        if path in seen:
            path.write_bytes((path.parents[1] / "base" / path.name).read_bytes())
        seen.append(path)
        return play(path, *rest)
    monkeypatch.setattr(resume, "play", forgetful)
    result = resume.evaluate_visibility_resume(tmp_path, points=(9,))
    assert (result["passed"], result["total"], result["repeatedFinishedCalls"]) == (0, 1, 8)


def test_every_shipped_skill_meets_the_contract():
    folders = sorted(path.name for path in skill_registry.SKILLS.iterdir() if path.is_dir())
    assert [row["name"] for row in skill_registry.catalog()] == folders and len(folders) >= 3
    good = skill_registry.read("visibility-report")["text"]
    assert skill_registry.problems("visibility-report", good) == []
    assert skill_registry.problems("other", good) and skill_registry.problems("visibility-report", "không có khai báo")
    assert "Final check" in skill_registry.problems("visibility-report", good.replace("## Final check", "## Kiểm"))[0]


def test_registry_only_reads_and_every_turn_fits_the_schema():
    assert all(name.startswith(("get_", "find_", "read_", "load_", "search_", "compare_")) for name in reader.TOOLS)
    assert all(set(item.schema["properties"]) <= set(reader.ARGUMENTS) for item in reader.TOOLS.values())
    reader.validate(reader.SCHEMA, turn(("get_metrics", {})))
    assert "wp_" not in reader.instructions(skill_registry.catalog()) and facts()["article"]
