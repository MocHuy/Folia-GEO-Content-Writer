"""Small offline fixture evaluation. Never imports the runtime entry point."""
import json
from pathlib import Path
from .store import TEMPLATE
from .agent.retrieval import retrieve, assess_evidence, inspect_text, assert_read_tool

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
    Path('.local/eval-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))
if __name__ == '__main__':
    main()
