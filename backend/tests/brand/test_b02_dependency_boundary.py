"""B02 must work with all B03-named modules unavailable, in a fresh interpreter."""
import subprocess
import sys


def test_b02_offline_without_b03_modules():
    script = '''
import importlib.abc
import io
import sys
class BlockB03(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("backend.domains.brand.prompt"):
            raise ImportError("B03 module unavailable")
sys.meta_path.insert(0, BlockB03())
from backend.domains.brand.brand_brief import analyze_brief
from backend.tools.demos.brand_brief_demo import DEMO_BRIEF, demo_candidate, DemoBriefClient
from backend.domains.brand.brief_analysis import analyze_brief_two_step
from backend.tools.trials.brief_trial import main
from backend.tools.diagnostics.brief_output_debug import BriefOutputRecorder
from backend.llm.client import Client
class Stub:
    def json(self, *args, **kwargs):
        return {"data": demo_candidate(), "model": "offline-stub", "usage": {}}
result = analyze_brief(DEMO_BRIEF, Stub(), max_repairs=0)
assert result["profile"]["attributes"]["name"]
assert analyze_brief_two_step(DEMO_BRIEF, DemoBriefClient(), max_repairs=0)["attempts"] == 2
assert main([], environ={}, output=io.StringIO()) == 0
assert not any(n.startswith("backend.domains.brand.prompt") for n in sys.modules)
'''
    result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
