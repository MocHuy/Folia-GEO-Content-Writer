"""The recorded UC07 cases replay offline and carry no evaluator labels."""
import json

from backend.tools.evaluations.eval_visibility_replay import RECORDING, evaluate_visibility_replay
from backend.paths import ROOT


def test_recorded_cases_pass_and_are_labelled_as_a_replay():
    scratch = ROOT / ".local"
    scratch.mkdir(exist_ok=True)
    result = evaluate_visibility_replay(scratch)
    assert result["mode"] == "replay-of-recorded-answers" and result["providerCalls"] == 0
    assert (result["passed"], result["total"]) == (6, 6)
    assert not list(scratch.glob("uc07-replay-*"))


def test_recording_holds_answers_only():
    recording = json.loads(RECORDING.read_text(encoding="utf-8"))
    assert len(recording["answers"]) == 25
    assert all(set(row) == {"question", "read", "paragraphs"} for row in recording["answers"])
