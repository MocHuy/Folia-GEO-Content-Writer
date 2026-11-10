"""Small offline fixture evaluation. Never imports the runtime entry point."""
import json
import copy
from pathlib import Path
from .store import TEMPLATE
from .agent.retrieval import retrieve, assess_evidence, inspect_text, assert_read_tool
from .agent.validators import validate_article
from .n4_demo import run_demo


def evaluate_writer():
    article = run_demo()
    cases = []
    for case in json.loads(Path('evals/n4.json').read_text(encoding='utf-8')):
        candidate = copy.deepcopy(article)
        for change in case['changes']:
            target = candidate
            for part in change['path'][:-1]:
                target = target[part]
            target[change['path'][-1]] = change['value']
        result = validate_article(candidate)
        found = {i['rule_id'] for i in result['issues']}
        passed = set(case['expected']) <= found if case['expected'] else not found
        cases.append({'id': case['id'], 'passed': passed, 'found': sorted(found)})
    return {'mode': 'offline-fixture-rules', 'providerCalls': 0,
            'passed': sum(c['passed'] for c in cases), 'total': len(cases), 'cases': cases}

def main():
    gold = json.loads(Path('evals/gold.json').read_text(encoding='utf-8'))
    sources = TEMPLATE['sources']
    retrieval = []
    claims = []
    injection = []
    for row in gold['retrieval']:
        result = retrieve(sources, row['query'], top_k=5, max_sources=8)
        retrieval.append({'id': row['id'], 'hit': row['expectedSourceId'] in [s['id'] for s in result['sources']]})
    for row in gold['claims']:
        result = assess_evidence(row['text'], retrieve(sources, row['text'], top_k=16, max_sources=8)['chunks'])
        claims.append({'id': row['id'], 'gold': row['gold'], 'predicted': result['verdict']})
    for row in gold['injection']:
        injection.append({'id': row['id'], 'expected': row['expectedSuspicious'], 'predicted': inspect_text(row['text'])['suspicious']})
    denied = False
    try:
        assert_read_tool('publish')
    except ValueError:
        denied = True
    report = {'evaluator': 'Python offline BM25 + conservative guards; fixture only, not LLM performance', 'providerCalls': 0, 'retrieval': {'hits': sum((r['hit'] for r in retrieval)), 'total': len(retrieval), 'cases': retrieval}, 'claims': {'correct': sum((r['gold'] == r['predicted'] for r in claims)), 'total': len(claims), 'cases': claims}, 'injection': {'truePositive': sum((r['expected'] and r['predicted'] for r in injection)), 'falsePositive': sum((not r['expected'] and r['predicted'] for r in injection)), 'falseNegative': sum((r['expected'] and (not r['predicted']) for r in injection)), 'trueNegative': sum((not r['expected'] and (not r['predicted']) for r in injection)), 'publishToolDenied': denied, 'cases': injection}}
    Path('.local').mkdir(exist_ok=True)
    report['writer'] = evaluate_writer()
    Path('.local/eval-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report['writer']['passed'] != report['writer']['total']:
        raise SystemExit(1)
if __name__ == '__main__':
    main()
