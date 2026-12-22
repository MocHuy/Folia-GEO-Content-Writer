"""Small offline fixture evaluation. Never imports the runtime entry point."""
import json
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from backend.core.fixtures import TEMPLATE
from backend.agent.article_text import blocks
from backend.agent.retrieval import retrieve, assess_evidence, inspect_text, assert_read_tool
from backend.domains.brand.eval_prompt_generation import evaluate_prompt_generation
from backend.domains.brand.visibility import mention_spans
from backend.domains.editorial.eval_calendar import evaluate_calendar
from backend.domains.editorial.validators import validate_article
from backend.tools.evaluations.eval_publishing import evaluate_publishing
from backend.tools.evaluations.eval_uc01_replay import evaluate_uc01_replay
from backend.tools.evaluations.eval_visibility_harness import evaluate_visibility_harness
from backend.tools.evaluations.eval_visibility_resume import evaluate_visibility_resume
from backend.tools.evaluations.eval_visibility_replay import evaluate_visibility_replay
from backend.tools.evaluations.eval_authoring import evaluate_refresh
from backend.tools.demos.n4_demo import run_demo
from backend.paths import EDITORIAL_EVAL_CASES, EVAL_REPORT, ROOT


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
        cases.append({'id': case['id'], 'passed': passed, 'expected': case['expected'], 'found': sorted(found)})
    return {'mode': 'offline-fixture-rules', 'providerCalls': 0,
            'passed': sum(c['passed'] for c in cases), 'total': len(cases), 'cases': cases}


def evaluate_editorial():
    dataset = json.loads(EDITORIAL_EVAL_CASES.read_text(encoding='utf-8'))
    cases = []
    for case in dataset['cases']:
        article = case['article']
        related = case['relatedArticles']
        expected = case['expected']
        validation = validate_article(article, related)
        expected_rules = {(item['rule_id'], item['location']) for item in expected['ruleFindings']}
        found_rules = {(item['rule_id'], item['location']) for item in validation['issues']}
        text_by_path = dict(blocks(article))
        text_by_path['metaDescription'] = article['metaDescription']
        cases.append({
            'id': case['id'], 'title': article['title'], 'excerpt': article['excerpt'],
            'expectedVerdict': expected['verdict'],
            'passed': expected_rules == found_rules and validation == validate_article(article, related),
            'expectedRules': [f'{rule} ({location})' for rule, location in sorted(expected_rules)],
            'foundRules': [f'{rule} ({location})' for rule, location in sorted(found_rules)],
            'seededFindings': [{
                **finding, 'excerpt': text_by_path.get(finding['location'], ''),
            } for finding in expected['seededFindings']],
        })
    return {'mode': 'offline-fixture-rules', 'passed': sum(c['passed'] for c in cases),
            'total': len(cases), 'cases': cases}


def evaluate_visibility_mentions():
    dataset = json.loads((ROOT / "evals/brand/uc-07-mentions.json").read_text(encoding="utf-8"))
    cases = []
    for case in dataset["cases"]:
        detected = sum(item["entity"] == "brand" for item in mention_spans(case["text"], dataset["brand"]))
        cases.append(dict(id=case["id"], group=case["group"], expected=case["expected"], detected=detected,
                          passed=detected == case["expected"]))
    total = len(cases)
    correct = sum(item["passed"] for item in cases)
    accuracy = correct / total
    return {"mode": dataset["origin"], "providerCalls": 0, "passed": total >= 50 and accuracy >= .9,
            "correct": correct, "total": total, "accuracy": accuracy, "cases": cases}


def evaluate_visibility_mentions_extended():
    """15 authored answers over four brands, scored against how a reader counts them. Reported only:
    the answer key keeps the cases the counter still gets wrong, so it is not a pass gate."""
    dataset = json.loads((ROOT / "evals/brand/uc-07-mentions-extended.json").read_text(encoding="utf-8"))
    cases = []
    for case in dataset["cases"]:
        spans = mention_spans(case["text"], dataset["brands"][case["brand"]])
        brand = sum(item["entity"] == "brand" for item in spans)
        rivals = sum(item["entity"] != "brand" for item in spans)
        certain = [sum(item["entity"] == "brand" and item["certain"] for item in spans),
                   sum(item["entity"] != "brand" and item["certain"] for item in spans)]
        expected = [case["brand_mentions"], case["competitor_mentions"]]
        cases.append(dict(id=case["id"], group=case["group"], expected=expected, detected=[brand, rivals],
                          certain=certain, passed=[brand, rivals] == expected,
                          # The agent may set uncertain mentions aside, never add one: it can only reach counts in this range.
                          reachable=all(low <= want <= high for low, want, high in zip(certain, expected, [brand, rivals]))))
    return {"mode": dataset["origin"], "providerCalls": 0, "gate": False, "correct": sum(c["passed"] for c in cases),
            "certainOnly": sum(c["certain"] == c["expected"] for c in cases),
            "reachableByAgent": sum(c["reachable"] for c in cases),
            "total": len(cases), "failed": [c for c in cases if not c["passed"]], "cases": cases}


def summarize_retrieval(cases):
    """Macro Recall@5 and all-gold hit rate for labeled offline queries."""
    recall, all_gold_hits = [], 0
    for case in cases:
        gold_ids = set(case.get('goldSourceIds') or ())
        if case.get('evaluation') != 'recall' or not gold_ids:
            continue
        ranked_ids = case.get('retrievedSourceIds', case.get('stages', {}).get('retrieval', {}).get('retrievedSourceIds', []))
        retrieved = set(list(dict.fromkeys(ranked_ids))[:5])
        matched = len(gold_ids & retrieved)
        recall.append(matched / len(gold_ids))
        all_gold_hits += matched == len(gold_ids)
    total = len(recall)
    return {'recallAt5': {'rate': sum(recall) / total if total else None, 'total': total},
            'allGoldHitAt5': {'rate': all_gold_hits / total if total else None, 'total': total}}


def main():
    gold = json.loads(Path('evals/gold.json').read_text(encoding='utf-8'))
    sources = TEMPLATE['sources']
    retrieval = []
    claims = []
    injection = []
    for row in gold['retrieval']:
        result = retrieve(sources, row['query'], top_k=5, max_sources=8)
        ranked_ids = list(dict.fromkeys(c['sourceId'] for c in result['chunks']))
        retrieval.append({'id': row['id'], 'hit': row['expectedSourceId'] in ranked_ids,
                          'evaluation': 'recall', 'goldSourceIds': [row['expectedSourceId']],
                          'retrievedSourceIds': ranked_ids})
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
    report['retrieval'].update(summarize_retrieval(retrieval))
    report['writer'] = evaluate_writer()
    report['refresh'] = evaluate_refresh()
    report['editorial'] = evaluate_editorial()
    report['calendar'] = evaluate_calendar()
    report['promptGeneration'] = evaluate_prompt_generation()
    report['visibilityMentions'] = evaluate_visibility_mentions()
    report['visibilityMentionsExtended'] = evaluate_visibility_mentions_extended()
    from backend.domains.brand.evaluation.acceptance import saved_report
    report['brandAcceptance'] = saved_report()
    recorded = ROOT / 'evals/brand/uc-01-b03-ben-gom-uit.json'
    report['promptGenerationRecorded'] = {'cases': [json.loads(recorded.read_text(encoding='utf-8'))]}
    EVAL_REPORT.parent.mkdir(exist_ok=True)
    publishing = evaluate_publishing(EVAL_REPORT.parent)
    report.update(publishing)
    report['uc01Replay'] = evaluate_uc01_replay(EVAL_REPORT.parent)
    report['visibilityReplay'] = evaluate_visibility_replay(EVAL_REPORT.parent)
    report['visibilityHarness'] = evaluate_visibility_harness(EVAL_REPORT.parent)
    report['visibilityResume'] = evaluate_visibility_resume(EVAL_REPORT.parent)
    with TemporaryDirectory(dir=EVAL_REPORT.parent) as directory:
        pending = Path(directory) / EVAL_REPORT.name
        pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        pending.replace(EVAL_REPORT)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if (not report['visibilityMentions']['passed']
            or report['uc01Replay']['recordedIntents']['accuracy'] < report['uc01Replay']['recordedIntents']['threshold']
            or any(report[key]['passed'] != report[key]['total']
                   for key in ('writer', 'refresh', 'editorial', 'calendar', 'promptGeneration', 'uc01Replay', 'visibilityReplay', 'visibilityHarness', 'visibilityResume', *publishing))):
        raise SystemExit(1)
if __name__ == '__main__':
    main()
