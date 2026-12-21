"""The extended UC07 mention set is reported, not gated. This test catches a regression, not an improvement."""
from backend.tools.evaluations.offline import evaluate_visibility_mentions_extended

# Cases the code alone may still count wrongly, each documented in docs/domains/01-brand-and-visibility/kien-truc-uc07.md:
# x06 "Hiền Trà" (other accents, read as a typo), x07 "mái hiên trà đá" and x15 "bánh xe đạp" (lowercase everyday phrases).
KNOWN_LIMITS = {"x06", "x07", "x15"}


def test_extended_mentions_fail_only_where_the_limits_are_documented():
    report = evaluate_visibility_mentions_extended()
    assert report["providerCalls"] == 0 and report["gate"] is False and report["total"] == 15
    failed = {case["id"] for case in report["failed"]}
    assert failed <= KNOWN_LIMITS, f"new failures: {sorted(failed - KNOWN_LIMITS)}"


def test_lowercase_phrases_are_left_to_the_agent_and_other_accents_are_not():
    """x07 and x15 are lowercase, so a verified reading may set them aside. x06 is capitalised: it stays counted,
    as the agent would otherwise drop real typos such as "Mốc Tả" (m29 of uc-07-mentions.json)."""
    report = evaluate_visibility_mentions_extended()
    assert [case["id"] for case in report["cases"] if not case["reachable"]] == ["x06"]
    assert all(case["certain"] == case["expected"] for case in report["cases"] if case["id"] in {"x07", "x15"})
