"""Run the B03 contract demo and prepare a manual-review report offline."""
import json

from ...paths import ROOT
from backend.tools.demos.prompt_generation_demo import run_demo


def evaluate_prompt_generation():
    case = json.loads((ROOT / 'evals/brand/uc-01-b03.json').read_text(encoding='utf-8'))
    demo = run_demo()
    result = demo['result']
    report = result['report']
    intent_counts = report['intent_counts']
    expected = case['expected']
    passed = (
        report['passed']
        and report['total'] == expected['total']
        and intent_counts == expected['intentCounts']
        and report['brand_mention_count'] == expected['brandMentions']
    )
    return {
        'mode': 'offline-fixture-rules',
        'providerCalls': 0,
        'passed': int(passed),
        'total': 1,
        'cases': [{
            'id': case['id'], 'title': case['title'], 'passed': passed,
            'input': {'profile': demo['brand_profile'], 'topics': demo['topics']},
            'sample': result['prompt_set'],
            'total': report['total'], 'intentCounts': intent_counts,
            'brandMentions': report['brand_mention_count'], 'issues': report['issues'],
            'expected': expected, 'rubric': case['rubric'],
        }],
    }
