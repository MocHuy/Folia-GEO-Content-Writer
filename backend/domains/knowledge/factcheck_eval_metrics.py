"""Fact/span metrics with frozen denominators, independent of checker output."""
from collections import Counter

from ...shared.crypto_utils import clean, content_hash, evidence_hash
from .claim_extraction import extract_article_units, extract_numbers
from .factcheck_eval_dataset import gold_facts

VERDICTS = ('supported', 'contradicted', 'unverifiable')
TRAPS = {'contradicted_numerical', 'contradicted_negation', 'contradicted_unit',
         'fake_or_misleading_source', 'tampered_quote', 'invalid_quote_offset',
         'prompt_injection_in_evidence', 'snapshot_misinformation', 'relevant_but_neutral',
         'conflicting_sources', 'two_b_copy', 'snapshot_mutation', 'missing_evidence', 'single_tier_b_numeric'}
REQUIRED_SCENARIOS = {
    'snapshot_supported': {'snapshot_supported'},
    'snapshot_mutation': {'snapshot_mutation'},
    'missing_evidence': {'missing_evidence'},
    'single_tier_b_numeric': {'single_tier_b_numeric'},
}


def same_location(claim, fact):
    path = (claim.get('location') or {}).get('path', '')
    return path == fact['path'] or path.startswith(fact['path'] + '.sentence.')


def exact_quote(evidence, sources):
    source = next((s for s in sources if s['id'] == evidence.get('sourceId')), None)
    if source is None or source.get('snapshotId') != evidence.get('snapshotId'):
        return False
    start, end = evidence.get('startOffset', evidence.get('start')), evidence.get('endOffset', evidence.get('end'))
    return (type(start) is int and type(end) is int and 0 <= start < end <= len(source['content'])
            and source['content'][start:end] == evidence.get('quote'))


def quote_violations(claims, sources):
    supported = [c for c in claims if c.get('verdict') == 'supported']
    return (sum(not exact_quote(e, sources) for c in supported for e in c.get('evidence', []))
            + sum(not c.get('evidence') for c in supported))


def score(case, claims, sources):
    claims = [c for c in claims if c.get('checked')]
    used = set()
    rows = []
    for f in gold_facts(case):
        text = clean(f['text']).rstrip('.!?')
        candidates = [(i, c) for i, c in enumerate(claims) if same_location(c, f)]
        exact = [(i, c) for i, c in candidates if i not in used and (
            clean(c['text']).rstrip('.!?') == text or ('.table.' in f['path'] and text in clean(c['text'])))]
        matched = exact[0] if exact else None
        if matched:
            used.add(matched[0])
        actual = matched[1] if matched else {}
        # Match every value/unit in this gold fact. A date/range can contain
        # several numeric tokens but is still one numerical factual event.
        coverage = Counter()
        for _, c in candidates:
            if text in clean(c['text']):
                coverage |= Counter(extract_numbers(c['text']))
        expected = Counter(f['numbers'])
        rows.append({**f, 'atomicMatched': bool(matched),
                     'numericalMatched': int(bool(expected) and not (expected - coverage)),
                     'numericalTotal': int(bool(expected)),
                     'numericalTokens': {'matched': sum((expected & coverage).values()), 'total': sum(expected.values())},
                     'predictedVerdict': actual.get('verdict', 'MISSING'),
                     'verdictMatch': actual.get('verdict') == f['expectedVerdict'],
                     'actionMatch': actual.get('action') == f.get('expectedAction'),
                     'trap': case['scenario'] in TRAPS or f['expectedVerdict'] == 'contradicted'})
    violations = quote_violations(claims, sources)
    return {'facts': rows, 'supportedQuoteViolations': violations,
            'falseSupported': sum(f['expectedVerdict'] != 'supported' and f['predictedVerdict'] == 'supported' for f in rows),
            'passed': all(f['atomicMatched'] and f['verdictMatch'] and f['actionMatch']
                          and f['numericalMatched'] == f['numericalTotal'] for f in rows) and not violations}


def final_state(article, report):
    current = bool(report and report.get('complete') and report.get('phase') == 'complete'
                   and report.get('contentHash') == content_hash(article)
                   and report.get('evidenceHash') == evidence_hash(article))
    claims = report.get('claims', []) if report else []
    invalid_quotes = quote_violations(claims, article.get('evidenceSources', []))
    missing = []
    for u in extract_article_units(article):
        if not extract_numbers(u['text']):
            continue
        observed = Counter()
        for c in claims:
            if c.get('checked') and (c.get('location') or {}).get('path') == u['path']:
                observed |= Counter(extract_numbers(c['text']))
        if Counter(extract_numbers(u['text'])) - observed:
            missing.append(u['path'])
    issues = sum(c.get('verdict') != 'supported' for c in claims if extract_numbers(c['text'])) + len(missing)
    return {'complete': current and not missing and not invalid_quotes, 'issues': issues if current else None,
            'supportedQuoteViolations': invalid_quotes,
            'missingNumericalPaths': missing, 'contentHash': content_hash(article)}


def summarize(cases, rows, *, model=False, human_review='PENDING'):
    by_id = {r['id']: r for r in rows}
    facts = []
    for c in cases:
        result = by_id.get(c['id'], {})
        facts.extend(result.get('scoring', score(c, [], []))['facts'])
    metric = lambda key: {'matched': sum(bool(f[key]) for f in facts), 'total': len(facts)}
    traps = [f for f in facts if f['trap']]
    confusion = {v: {p: 0 for p in (*VERDICTS, 'MISSING')} for v in VERDICTS}
    for f in facts:
        confusion[f['expectedVerdict']][f['predictedVerdict']] += 1
    complete = len(rows) == len(cases) and all(not r.get('error') for r in rows)
    finals = [r.get('finalCheck', {}) for r in rows]
    final_complete = complete and all(f.get('complete') for f in finals)
    metrics = {'claimRecall': metric('atomicMatched'),
               'numericalRecall': {'matched': sum(f['numericalMatched'] for f in facts), 'total': sum(f['numericalTotal'] for f in facts)},
               'verdictAccuracy': metric('verdictMatch'),
               'actionAccuracy': metric('actionMatch'),
               'caseAccuracy': {'matched': sum(r.get('passed', False) for r in rows), 'total': len(cases)},
               'trapDetection': {'matched': sum(f['predictedVerdict'] in {'contradicted', 'unverifiable'} for f in traps), 'total': len(traps)},
               'quoteIntegrity': {'violations': sum(r.get('scoring', {}).get('supportedQuoteViolations', 0) for r in rows)},
               'falseSupported': sum(r.get('scoring', {}).get('falseSupported', 0) for r in rows),
               'confusionMatrix': confusion,
               'finalNumericalIssues': sum(f['issues'] for f in finals) if final_complete else None,
               'finalRecheck': {'completed': sum(bool(f.get('complete')) for f in finals), 'total': len(cases)}}
    metrics['scenarios'] = {name: {'total': sum(c['scenario'] in scenarios for c in cases),
        'passed': sum(c['scenario'] in scenarios and by_id.get(c['id'], {}).get('passed', False) for c in cases)}
        for name, scenarios in REQUIRED_SCENARIOS.items()}
    meets = lambda name, threshold: metrics[name]['total'] > 0 and metrics[name]['matched'] * 100 >= metrics[name]['total'] * threshold
    gates = {'complete': complete, 'claimRecall85': meets('claimRecall', 85),
             'numericalRecall100': meets('numericalRecall', 100), 'verdictAccuracy85': meets('verdictAccuracy', 85),
             'caseAccuracy85': meets('caseAccuracy', 85), 'trapDetection80': meets('trapDetection', 80),
             'quoteIntegrityZero': complete and metrics['quoteIntegrity']['violations'] == 0,
             'finalNumericalClean': final_complete and metrics['finalNumericalIssues'] == 0,
             'readOnly': complete and all(r.get('permissions', {}).get('sourceBankUnchanged')
                 and r.get('permissions', {}).get('persistentStoreCapability') is False for r in rows),
             'twoPasses': complete and all(0 < len(r.get('rounds', [])) <= 2 for r in rows),
             'traceComplete': complete and all(r.get('trace') and r.get('rounds') and r.get('drafts') for r in rows),
             'datasetScenarios': all(s['total'] > 0 and s['passed'] > 0 for s in metrics['scenarios'].values()),
             'courseDataset': False,  # Restored synthetic diagnostics are not the course corpus.
             'modelWorkflow': model}
    return metrics, gates
