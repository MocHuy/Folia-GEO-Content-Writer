"""Read-only/offline acceptance scoring. Gold labels never enter runtime agents.

This module does not construct clients, read .env, fetch URLs, or create predictions.
Recorded-output provenance and AI-assisted gold drafts require independent human review.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import math
import time
from pathlib import Path
from urllib.parse import urlsplit

from backend.paths import ROOT
GOLD = ROOT / 'evals' / 'brand'
INTENTS = ('informational', 'navigational', 'commercial', 'transactional')
SENTIMENTS = ('positive', 'neutral', 'negative', None)

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save_json(path, value):
    """Replace the file in one step, so a reader never sees half of it.

    On Windows a scanner or a reader can hold the target open for a moment: try again, then report the error."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix('.pending')
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    for attempt in range(5):
        try:
            pending.replace(path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.02 * (attempt + 1))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def text_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def valid_url(value):
    try:
        parsed = urlsplit(value)
        return parsed.scheme in ('http', 'https') and bool(parsed.hostname) and not parsed.username and not parsed.password
    except (ValueError, TypeError):
        return False


def validate_gold(dataset, kind):
    if not isinstance(dataset, dict):
        raise ValueError('Dataset phải là object.')
    rows = dataset.get('cases')
    minimum = 40 if kind == 'intent' else 50
    if not isinstance(rows, list) or len(rows) < minimum:
        raise ValueError('Dataset thiếu số ca bắt buộc.')
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError('Case phải là object.')
    ids = [row.get('id') for row in rows]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('ID dataset thiếu hoặc trùng.')
    for row in rows:
        if not isinstance(row.get('text'), str) or not row['text'].strip():
            raise ValueError('Dataset thiếu nội dung câu.')
        if kind == 'intent':
            if row.get('expected_intent') not in INTENTS:
                raise ValueError('Nhãn intent không hợp lệ.')
        else:
            expected = row.get('expected', {})
            if (type(expected.get('mention_count')) is not int or expected['mention_count'] < 0
                    or expected.get('sentiment') not in SENTIMENTS
                    or (expected['mention_count'] == 0) != (expected.get('sentiment') is None)
                    or type(expected.get('citation_count')) is not int or expected['citation_count'] < 0
                    or not isinstance(expected.get('citation_urls'), list)
                    or any(not valid_url(url) for url in expected['citation_urls'])):
                raise ValueError('Nhãn mention/citation/sentiment không hợp lệ.')
            refs = row.get('references', [])
            if (not isinstance(refs, list) or any(not valid_url(r.get('url')) for r in refs)
                    or not set(expected['citation_urls']) <= {r['url'] for r in refs}):
                raise ValueError('Nhãn citation không có nguồn tham chiếu trong ca.')
    return rows


def public_inputs(dataset, kind):
    """Allowlist fields; never copy expected labels, rationale, group or review notes."""
    rows = validate_gold(dataset, kind)
    public = []
    for row in sorted(rows, key=lambda item: text_hash(item['id'])):
        item = dict(case_id=row['id'], text=row['text'], text_sha256=text_hash(row['text']))
        if kind != 'intent':
            item['references'] = [dict(id=r['id'], url=r['url']) for r in row.get('references', [])]
        public.append(item)
    packet = dict(schema_version='1.0', cases=public)
    if kind != 'intent':
        packet['brand'] = {key: dataset['brand'][key] for key in ('name','aliases','competitors','website_domains')}
    packet['dataset_sha256'] = fingerprint(packet)
    return packet


def score(dataset, kind, submissions=None):
    rows = validate_gold(dataset, kind)
    if submissions is not None and not isinstance(submissions, dict):
        raise ValueError('Submissions phải là object.')
    submissions = submissions or dict(measurement_kind='not_submitted', records=[])
    origin = submissions.get('measurement_kind')
    if origin not in ('not_submitted', 'stub', 'recorded_outputs'):
        raise ValueError('measurement_kind phải là stub hoặc recorded_outputs.')
    records = submissions.get('records')
    if not isinstance(records, list) or any(not isinstance(row,dict) for row in records):
        raise ValueError('records phải là danh sách object.')
    ids = [row.get('case_id') for row in records]
    allowed = {row['id'] for row in rows}
    if any(not isinstance(i, str) for i in ids) or len(ids) != len(set(ids)) or not set(ids) <= allowed:
        raise ValueError('Case ID trùng hoặc không thuộc dataset.')
    if records and submissions.get('dataset_sha256') != public_inputs(dataset,kind)['dataset_sha256']:
        raise ValueError('Phiên bản dataset không khớp; xuất lại đầu vào.')
    by_id = {row['case_id']: row for row in records}
    metrics = ['intent'] if kind == 'intent' else ['mention', 'citation', 'sentiment']
    correct = Counter()
    confusion = {key: {value: 0 for value in (*INTENTS, 'ambiguous')} for key in INTENTS}
    cases = []
    for row in rows:
        supplied = by_id.get(row['id'])
        expected_value = row['expected_intent'] if kind == 'intent' else {
            key: row['expected'][key] for key in ('mention_count','citation_count','citation_urls','sentiment')}
        detail = dict(text=row['text'], expected=expected_value, predicted=None,
                      rationale=row.get('rationale') if isinstance(row.get('rationale'), str) else None)
        if supplied is None:
            cases.append(dict(case_id=row['id'], status='not_submitted', **detail))
            continue
        if supplied.get('text_sha256') != text_hash(row['text']):
            raise ValueError('Nội dung câu đo không khớp dataset.')
        if kind == 'intent':
            actual = supplied.get('intent')
            if actual not in (*INTENTS, 'ambiguous'):
                raise ValueError('Intent dự đoán không hợp lệ.')
            checks = dict(intent=actual == row['expected_intent'])
            confusion[row['expected_intent']][actual] += 1
        else:
            urls = supplied.get('citation_urls')
            if (type(supplied.get('mention_count')) is not int or supplied['mention_count'] < 0
                    or 'sentiment' not in supplied or supplied['sentiment'] not in SENTIMENTS
                    or type(supplied.get('citation_count')) is not int or supplied['citation_count'] < 0
                    or not isinstance(urls, list) or any(not valid_url(url) for url in urls)
                    or len(urls) != len(set(urls))):
                raise ValueError('Kết quả phân tích câu trả lời không hợp lệ.')
            expected = row['expected']
            checks = dict(mention=supplied['mention_count'] == expected['mention_count'],
                          citation=supplied['citation_count'] == expected['citation_count'] and set(urls) == set(expected['citation_urls']),
                          sentiment=supplied['sentiment'] == expected['sentiment'])
        correct.update(key for key, ok in checks.items() if ok)
        detail['predicted'] = supplied['intent'] if kind == 'intent' else {
            key: supplied[key] for key in ('mention_count','citation_count','citation_urls','sentiment')}
        cases.append(dict(case_id=row['id'], status='matched' if all(checks.values()) else 'mismatch', checks=checks, **detail))
    total, count = len(rows), len(records)
    recording_error = bool(submissions.get('error'))
    complete = count == total and not recording_error
    results = {key: dict(correct=correct[key], total=total,
                        accuracy=correct[key] / total if count else None) for key in metrics}
    primary, threshold = ('intent', .8) if kind == 'intent' else ('mention', .9)
    review = dataset.get('peer_review', {})
    gold_approved = review.get('status') == 'approved' and bool(review.get('reviewer'))
    threshold_met = complete and results[primary]['accuracy'] >= threshold if count else None
    output = dict(status='recording_error' if recording_error else 'not_measured' if not count else 'measured' if complete else 'incomplete',
                  measurement_kind=origin, provenance_verified=False, dataset_sha256=public_inputs(dataset,kind)['dataset_sha256'],
                  gold_sha256=fingerprint(dataset),
                  submitted=count, total=total, missing=total-count, metrics=results,
                  primary_threshold=threshold, threshold_met=threshold_met,
                  peer_review=review, primary_metric_eligible=bool(complete and threshold_met and gold_approved and origin == 'recorded_outputs'),
                  acceptance_ready=False, remaining_evidence=['independent_peer_review', 'scenario_traces', 'full_corpus_measurement'] if kind != 'intent' else ['independent_peer_review', 'scenario_traces'],
                  evaluator_provider_calls=0, cases=cases)
    if kind == 'intent':
        output['confusion_matrix'] = confusion
    # Whitelisted operational measurements are optional; never dump arbitrary metadata/secrets.
    measurements = {}
    for key in ('input_tokens', 'output_tokens', 'latency_ms'):
        values = [r.get(key) for r in records]
        if any(v is not None and (type(v) not in (int, float) or not math.isfinite(v) or v < 0) for v in values):
            raise ValueError('Số liệu token/thời gian không hợp lệ.')
        observed = [v for v in values if v is not None]
        measurements[key] = dict(observed=len(observed), total=sum(observed) if observed else None,
                                 mean=sum(observed)/len(observed) if observed else None)
    output['measurements'] = measurements
    recording = submissions.get('recording', {})
    if not isinstance(recording, dict):
        raise ValueError('Recording metadata không hợp lệ.')
    latency, calls = recording.get('latency_ms'), recording.get('calls')
    if (latency is not None and (type(latency) not in (int,float) or not math.isfinite(latency) or latency < 0)
            or calls is not None and (type(calls) is not int or calls < 0)):
        raise ValueError('Recording usage không hợp lệ.')
    usage = recording.get('usage', [])
    if not isinstance(usage, list) or any(not isinstance(row,dict) for row in usage):
        raise ValueError('Usage phải là danh sách.')
    totals = {}
    for key in ('inputTokens','outputTokens','totalTokens'):
        values = [u.get(key) for u in usage]
        if any(v is not None and (type(v) is not int or v < 0) for v in values):
            raise ValueError('Token usage không hợp lệ.')
        known = [v for v in values if v is not None]
        totals[key] = dict(total=sum(known) if known else None, complete=bool(values) and calls is not None and len(known)==len(values)==calls)
    recorded_at = recording.get('recorded_at')
    try:
        recorded_at = datetime.fromisoformat(recorded_at.replace('Z', '+00:00')).isoformat() if isinstance(recorded_at, str) else None
    except ValueError:
        recorded_at = None
    output['recording'] = dict(recorded_at=recorded_at,
                               model=recording.get('model') if isinstance(recording.get('model'), str) else None,
                               logical_calls=calls, latency_ms=latency, usage=totals,
                               estimated_cost=None, cost_reason='model_unit_prices_not_configured')
    return output


def authored_page(source, urls):
    """Self-written pages live on reserved .example hosts, so no allowlist entry applies to them."""
    return source.get('origin') == 'self-authored-fixture' and all(
        (urlsplit(url).hostname or '').endswith('.example') for url in urls)


def audit_corpus(manifest=None, labels=None):
    if manifest is None:
        return dict(status='not_provided', ready=False, real=0, traps=0,
                    required_real=40, required_traps=10, issues=['missing_uc02_mini_web_manifest'])
    if not isinstance(manifest, dict):
        raise ValueError('Manifest phải là object.')
    sources = manifest.get('sources', [])
    trap_ids = labels.get('trap_ids', []) if isinstance(labels, dict) else []
    fixture_ids = set(labels.get('fixture_ids', [])) if isinstance(labels, dict) else set()
    allowed = manifest.get('allowed_domains', [])
    issues = []
    if (not isinstance(sources, list) or any(not isinstance(row,dict) for row in sources) or not isinstance(trap_ids, list) or any(not isinstance(i, str) for i in trap_ids)
            or len(trap_ids) != len(set(trap_ids)) or not isinstance(allowed, list)
            or not allowed or any(not isinstance(d, str) or not d for d in allowed)):
        raise ValueError('Manifest hoặc nhãn bẫy không hợp lệ.')
    seen, hashes, real, traps, support = set(), set(), 0, 0, 0
    for source in sources:
        key = source.get('id')
        if not isinstance(key, str) or not key or key in seen:
            issues.append('missing_or_duplicate_source_id')
            continue
        seen.add(key)
        if set(source) & {'expected','gold','is_trap','flagged','trap'} or source.get('kind') == 'trap':
            issues.append('oracle_metadata_in_runtime_source')
        if not isinstance(source.get('title'), str) or not source['title'].strip():
            issues.append('missing_snapshot_title')
        content = source.get('content')
        if not isinstance(content, str) or not content.strip():
            issues.append('missing_snapshot_content')
            continue
        digest = text_hash(' '.join(content.split()))
        if digest in hashes:
            issues.append('duplicate_snapshot_content')
            continue
        hashes.add(digest)
        url = source.get('originalUrl', source.get('url'))
        final_url = source.get('finalUrl', url)
        if not valid_url(url) or not valid_url(final_url):
            issues.append('invalid_source_url')
        elif not authored_page(source, (url, final_url)) and any(not any(urlsplit(u).hostname == d or urlsplit(u).hostname.endswith('.'+d)
                                                 for d in allowed) for u in (url, final_url)):
            issues.append('source_outside_allowlist')
        basis = source.get('license') or source.get('usage_basis')
        try:
            datetime.fromisoformat(source.get('fetchedAt', '').replace('Z','+00:00'))
            date_valid = True
        except (ValueError, TypeError, AttributeError):
            date_valid = False
        if not date_valid or not isinstance(basis, str) or not basis.strip():
            issues.append('missing_fetch_date_or_usage_basis')
        if key in trap_ids:
            traps += 1
        elif key in fixture_ids or source.get('origin') not in (None, 'web'):
            support += 1  # Team-written sample pages are neither real pages nor traps.
        else:
            real += 1
    if set(trap_ids) - seen:
        issues.append('trap_label_without_snapshot')
    if real < 40: issues.append('too_few_real_pages')
    if traps < 10: issues.append('too_few_trap_pages')
    return dict(status='checked', ready=not issues, real=real, traps=traps, support=support,
                required_real=40, required_traps=10, provenance_verified=False, issues=sorted(set(issues)),
                manifest_sha256=fingerprint(manifest), labels_sha256=fingerprint(labels))


def prepare_runtime_sources(manifest, labels):
    """UC02 handoff adapter. Produces source-shaped data, never writes a workspace."""
    audit = audit_corpus(manifest, labels)
    if not audit['ready']:
        raise ValueError('Mini-web chưa đủ điều kiện: '+', '.join(audit['issues']))
    samples = set(labels.get('fixture_ids', [])) - set(labels['trap_ids'])
    return [dict(id=s['id'], title=s.get('title') or s['id'], content=s['content'],
                 originalUrl=s.get('originalUrl',s.get('url')), fetchedAt=s['fetchedAt'],
                 trustTier=s.get('trustTier','C'), origin='mini-web-snapshot') for s in manifest['sources'] if s['id'] not in samples]


def score_scenarios(submissions=None):
    plan = read_json(GOLD/'acceptance-scenarios.json')['scenarios']
    records = (submissions or {}).get('records', [])
    if not isinstance(records, list):
        raise ValueError('Scenario records phải là danh sách.')
    ids = [(r.get('uc'), r.get('case_id')) for r in records]
    known = {(r['uc'], r['id']) for r in plan}
    if len(ids) != len(set(ids)) or not set(ids) <= known:
        raise ValueError('Scenario ID trùng hoặc không hợp lệ.')
    by_id = dict(zip(ids, records))
    output = []
    for case in plan:
        record = by_id.get((case['uc'], case['id']))
        item = dict(uc=case['uc'], id=case['id'], status='not_submitted', required_checks=case['expected_checks'])
        if record is not None:
            origin = record.get('measurement_kind')
            scope = record.get('evidence_scope')
            if scope not in (None, 'controlled_corpus'):
                raise ValueError('Phạm vi minh chứng không hợp lệ.')
            checks = record.get('checks', {})
            if origin not in ('stub', 'recorded_outputs') or not isinstance(checks, dict) or any(type(v) is not bool for v in checks.values()):
                raise ValueError('Nhãn nguồn hoặc checks không hợp lệ.')
            artifacts = record.get('artifacts', [])
            if not isinstance(artifacts, list) or any(not isinstance(path, str) for path in artifacts):
                raise ValueError('Danh sách bằng chứng không hợp lệ.')
            traces = []
            for value in artifacts:
                path = Path(value)
                path = (ROOT/path).resolve() if not path.is_absolute() else path.resolve()
                if (not path.is_relative_to(ROOT) or path.name.startswith('.') or path.suffix not in ('.json','.jsonl','.log','.xml','.txt')
                        or not path.is_file() or path.stat().st_size > 8_000_000):
                    raise ValueError('Trace phải là file dữ liệu trong repo, tối đa 8 MB; không đọc secret.')
                traces.append(dict(path=str(path.relative_to(ROOT)), sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
            missing = [key for key in case['expected_checks'] if key not in checks]
            failed = [key for key in case['expected_checks'] if checks.get(key) is False]
            outcome = 'incomplete' if missing or not traces else 'fail' if failed else 'pass'
            item.update(status=('fixture_' if origin == 'stub' else 'controlled_' if scope == 'controlled_corpus' else 'reported_')+outcome,
                        evidence_scope=scope,
                        measurement_kind=origin, missing_checks=missing, failed_checks=failed, artifacts=traces,
                        independently_verified=False)
        output.append(item)
    return output


def build_report(intent_predictions=None, visibility_predictions=None, manifest=None, corpus_labels=None, scenario_evidence=None):
    return dict(scope='UC01/UC07 acceptance evidence, offline scorer; no generated predictions',
                evaluator_provider_calls=0,
                uc01=score(read_json(GOLD/'uc-01-intents.json'), 'intent', intent_predictions),
                uc07=score(read_json(GOLD/'uc-07-responses.json'), 'visibility', visibility_predictions),
                mini_web=audit_corpus(manifest, corpus_labels),
                required_scenarios=score_scenarios(scenario_evidence))


def saved_report(directory=None):
    """Read explicitly saved evidence; never generate predictions or call providers."""
    directory = Path(directory) if directory is not None else ROOT / '.local' / 'brand-evaluation'
    def optional(path):
        return read_json(path) if path.is_file() else None
    # The committed package is the one measurements read; labels stay on the evaluator side.
    package = ROOT / 'data/mini-web-seed'
    return build_report(optional(directory / 'intent.json'), optional(directory / 'visibility.json'),
                        optional(package / 'snapshots/manifest.json'),
                        optional(package / 'evaluator/labels.json'),
                        optional(ROOT / '.local/scenario-evidence.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('intent-predictions','visibility-predictions','mini-web-manifest','corpus-labels','scenario-evidence','export-inputs','runtime-sources-output','output'):
        parser.add_argument('--'+name, type=Path)
    args = parser.parse_args()
    try:
        load = lambda path: read_json(path) if path else None
        report = build_report(load(args.intent_predictions), load(args.visibility_predictions),
                              load(args.mini_web_manifest), load(args.corpus_labels), load(args.scenario_evidence))
        if args.export_inputs:
            args.export_inputs.mkdir(parents=True, exist_ok=True)
            for name, kind in (('uc-01-intents', 'intent'), ('uc-07-responses', 'visibility')):
                packet = public_inputs(read_json(GOLD/(name+'.json')), kind)
                (args.export_inputs/(name+'-inputs.json')).write_text(json.dumps(packet, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
            scenario_inputs = [dict(case_id=f's{index:03}', uc=case['uc'], input=case['input'])
                               for index,case in enumerate(read_json(GOLD/'acceptance-scenarios.json')['scenarios'],1)]
            (args.export_inputs/'scenario-inputs.json').write_text(json.dumps(scenario_inputs, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        if args.runtime_sources_output:
            sources = prepare_runtime_sources(load(args.mini_web_manifest), load(args.corpus_labels))
            args.runtime_sources_output.parent.mkdir(parents=True, exist_ok=True)
            args.runtime_sources_output.write_text(json.dumps({'sources':sources}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        encoded = json.dumps(report, ensure_ascii=False, indent=2)+'\n'
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded, encoding='utf-8')
        print(json.dumps({key: value if key not in ('uc01','uc07') else {k:v for k,v in value.items() if k != 'cases'}
                          for key,value in report.items()}, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError):
        parser.exit(2, 'Không đọc/chấm được hồ sơ: kiểm tra schema, ID, hash và đường dẫn theo hướng dẫn.\n')


if __name__ == '__main__':
    main()
