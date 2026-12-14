"""The offline harness cases pass, and they notice when a guard is taken away."""
import pytest

from backend.agent import skill_registry
from backend.domains.brand import visibility_report_agent as reader
from backend.tools.evaluations.eval_visibility_harness import evaluate_visibility_harness, facts, turn


def failing(tmp_path):
    return {row["id"] for row in evaluate_visibility_harness(tmp_path)["cases"] if not row["passed"]}


def test_every_harness_case_passes(tmp_path):
    result = evaluate_visibility_harness(tmp_path)
    assert (result["passed"], result["total"], result["providerCalls"]) == (8, 8, 0)


@pytest.mark.parametrize("name, broken, case", [
    ("invented", lambda *_: [], "compaction-then-resume"),
    ("missing", lambda *_: [], "writes-before-reading"),
    ("compact", lambda *_: None, "compaction-then-resume"),
    ("failed", lambda *_: [], "failing-tool"),
])
def test_a_removed_guard_fails_its_case(tmp_path, monkeypatch, name, broken, case):
    monkeypatch.setattr(reader, name, broken)
    assert case in failing(tmp_path)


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
