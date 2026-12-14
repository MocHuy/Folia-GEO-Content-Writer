"""B01 proposal: offline structure and cross-document validation only.

No provider, storage, dotenv, or evaluator imports. JSON schemas are exported by
`python -m backend.contracts.brand_visibility` for non-Python consumers.
"""
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


def obj(properties):
    return dict(type='object', properties=properties, required=list(properties), additionalProperties=False)


def array(items, **limits):
    return dict(type='array', items=items, **limits)


def enum(*values):
    return {'enum': list(values)}


def nullable(schema):
    return {'anyOf': [schema, {'type': 'null'}]}


TEXT = dict(type='string', minLength=1, pattern=r'\S')
ID = dict(type='string', pattern=r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
POS = dict(type='integer', minimum=1)
COUNT = dict(type='integer', minimum=0)
NUMBER = dict(type='number', minimum=0)
STRINGS = array(TEXT, uniqueItems=True)
REF = obj({'id': ID, 'version': POS})
STAMP = dict(type='string', format='date-time')
HASH = dict(type='string', pattern='^[a-f0-9]{64}$')
ERROR = obj({'code': ID, 'stage': enum('input', 'generation', 'retrieval', 'provider', 'analysis', 'budget'),
             'message': TEXT, 'retryable': {'type': 'boolean'}})
BASE = {'schema_version': {'const': '1.0.0'}, 'id': ID, 'version': POS}


def document(name, fields):
    return {'$schema': 'https://json-schema.org/draft/2020-12/schema',
            '$id': f'urn:folio:n2-b01:{name}:1.0.0', 'title': name,
            **obj({**BASE, **fields})}


BRAND = document('BrandProfile', {
    'sources': array(obj({'id': ID, 'kind': enum('brief', 'brand_kit', 'clarification'),
                          'reference': TEXT, 'text': TEXT}), minItems=1),
    'attributes': obj({key: nullable(TEXT) for key in
                       ('name', 'tagline', 'description', 'audience', 'voice')} | {
        'aliases': STRINGS, 'products': STRINGS, 'forbidden': STRINGS,
        'website_domains': array(dict(type='string', pattern=r'^[a-z0-9]+(?:[.-][a-z0-9]+)*\.[a-z]{2,}$'), uniqueItems=True),
        'personas': array(obj({'id': ID, 'name': TEXT, 'need': TEXT})),
        'competitors': array(obj({'id': ID, 'name': TEXT, 'aliases': STRINGS})),
        'claims': array(obj({'text': TEXT, 'status': enum('unverified', 'supported'),
                             'evidence_refs': STRINGS}))}),
    'provenance': array(obj({'path': TEXT, 'source_id': ID, 'quote': TEXT,
                            'start': {**COUNT, 'description': 'Unicode code point offset, inclusive.'},
                            'end': {**POS, 'description': 'Exclusive; runtime enforces 0 <= start < end <= source length and exact quote.'}})),
    'missing_info': STRINGS,
    'confirmed_absent': {**STRINGS, 'description': 'Attribute names explicitly confirmed absent by a source; disjoint from missing_info.'},
    'clarification_questions': array(obj({'field': TEXT, 'question': TEXT})),
    'errors': array(ERROR),
})
PROMPTS = document('PromptSet', {
    'brand_profile': REF, 'topics': array(TEXT, minItems=1, maxItems=3, uniqueItems=True),
    'prompts': array(obj({'id': ID, 'text': TEXT,
                         'intent': enum('informational', 'navigational', 'commercial', 'transactional'),
                         'topic': TEXT, 'persona': ID, 'keywords': array(TEXT, minItems=1, uniqueItems=True),
                         'mentions_brand': {'type': 'boolean'}}), minItems=1),
    'errors': array(ERROR),
})
CORPUS = obj({'snapshot': REF, 'content_sha256': HASH, 'index': REF, 'article_revisions': array(REF)})
CONFIG = document('MeasurementConfig', {
    'brand_profile': REF, 'prompt_set': REF,
    'prompt_ids': array(ID, minItems=1, uniqueItems=True),
    'mode': enum('mini_web_llm_retrieval'),
    'model': obj({'provider': ID, 'name': TEXT, 'revision': TEXT,
                  'temperature': dict(type='number', minimum=0, maximum=2),
                  'top_p': dict(type='number', exclusiveMinimum=0, maximum=1),
                  'max_output_tokens': POS, 'seed': nullable(COUNT)}),
    'system_prompt': obj({'reference': REF, 'content_sha256': HASH}),
    'retrieval': obj({'implementation': REF, 'top_k': POS, 'chunker': REF, 'embedding_model': nullable(REF)}),
    'corpora': obj({'before': CORPUS, 'after': CORPUS}),
    'repeats': dict(type='integer', minimum=3),
    'analysis_policy': REF,
    'budget': obj({'max_calls': POS, 'max_tokens': POS, 'max_cost': nullable(NUMBER), 'currency': {'const': 'USD'}}),
    'retry': obj({'max_retries': dict(type='integer', minimum=0, maximum=3),
                  'backoff_seconds': dict(type='number', exclusiveMinimum=0)}),
})
# Aggregate observations supplied by a future parser, never synthesized here.
STAT = obj({'n': COUNT, 'missing': COUNT, 'mean': nullable({'type': 'number'}),
            'std': nullable(NUMBER), 'unavailable_reason': nullable(TEXT)})
SOV = obj({**STAT['properties'],
           'pooled': obj({'included': COUNT, 'missing': COUNT,
                          'brand_mentions': nullable(COUNT), 'competitor_mentions': nullable(COUNT),
                          'value': nullable(dict(type='number', minimum=0, maximum=100))})})
SOV['description'] = ('mean/std describe response ratios; pooled.value is the ratio of total mentions '
                      'over included responses in one phase. These are distinct estimands.')
METRICS = obj({name: SOV if name == 'share_of_voice' else STAT
               for name in ('brand_mentions', 'citation', 'share_of_voice', 'sentiment', 'prominence')})
USAGE = obj({'provider_calls': COUNT, 'cache_hits': COUNT, 'input_tokens': nullable(COUNT),
             'output_tokens': nullable(COUNT), 'cost': nullable(NUMBER), 'currency': {'const': 'USD'}})
RESULT = document('MeasurementResult', {
    'config': REF, 'origin': enum('fixture', 'provider'), 'created_at': STAMP,
    'status': enum('pending', 'running', 'partial', 'completed', 'failed', 'cancelled'),
    'progress': obj({'total': POS, 'succeeded': COUNT, 'failed': COUNT, 'pending': COUNT}),
    'tasks': array(obj({'prompt_id': ID, 'phase': enum('before', 'after'), 'repeat': POS,
                        'status': enum('succeeded', 'failed'), 'attempts': POS,
                        'response': nullable(obj({'text': nullable(TEXT), 'reference': nullable(TEXT), 'sha256': HASH})),
                        'analysis_reference': nullable(TEXT),
                        'usage': USAGE, 'errors': array(ERROR)})),
    'metrics': obj({'before': METRICS, 'after': METRICS}),
    'usage': USAGE, 'errors': array(ERROR),
})
SCHEMAS = dict(BrandProfile=BRAND, PromptSet=PROMPTS, MeasurementConfig=CONFIG, MeasurementResult=RESULT)


class ContractError(ValueError):
    """Safe machine-readable errors; does not echo brief/provider contents."""

    def __init__(self, issues):
        self.issues = issues
        super().__init__('; '.join(f"{e['path']}: {e['code']}" for e in issues))


def validate_structure(kind, value):
    """Raises ContractError. Does not assess truth, intent, or language quality."""
    def finite(node):
        if isinstance(node, float) and not math.isfinite(node):
            raise ContractError([dict(path='/', code='non_finite_number')])
        if isinstance(node, dict):
            for child in node.values():
                finite(child)
        if isinstance(node, list):
            for child in node:
                finite(child)
    finite(value)
    errors = list(Draft202012Validator(SCHEMAS[kind], format_checker=FormatChecker()).iter_errors(value))
    if errors:
        raise ContractError([{'path': '/' + '/'.join(map(str, e.absolute_path)),
                              'code': f'schema.{e.validator}'} for e in errors])
    return value


def ref(value):
    return {'id': value['id'], 'version': value['version']}


def validate_contract(kind, value, *, brand=None, prompts=None, config=None):
    """Structure + deterministic invariants. Related snapshots are mandatory.

    Callers must resolve immutable references, not silently select latest data.
    """
    validate_structure(kind, value)
    issues = []

    def check(condition, path, code):
        if not condition:
            issues.append(dict(path=path, code=code))

    def unique(rows, path):
        check(len({r['id'] for r in rows}) == len(rows), path, 'duplicate_id')

    if kind == 'BrandProfile':
        sources = {s['id']: s for s in value['sources']}
        unique(value['sources'], '/sources')
        for key in ('personas', 'competitors'):
            unique(value['attributes'][key], '/attributes/' + key)
        leaves = {}

        def walk(node, path):
            if isinstance(node, dict):
                for k, v in node.items():
                    # Only these claim fields are system metadata, not source facts.
                    claim_metadata = path.startswith('/attributes/claims/') and k in ('status', 'evidence_refs')
                    if k != 'id' and not claim_metadata:
                        walk(v, path + '/' + k)
            elif isinstance(node, list):
                for i, v in enumerate(node):
                    walk(v, path + '/' + str(i))
            elif node is not None:
                leaves[path] = node
        walk(value['attributes'], '/attributes')
        absent = set(value['confirmed_absent'])
        for key in absent:
            # An absence assertion is a sourced fact at the whole-field path.
            if key in value['attributes']:
                leaves['/attributes/' + key] = None
        covered = set()
        for i, p in enumerate(value['provenance']):
            source = sources.get(p['source_id'])
            check(source is not None
                  and 0 <= p['start'] < p['end'] <= len(source['text'])
                  and source['text'][p['start']:p['end']] == p['quote'],
                  f'/provenance/{i}', 'invalid_source_span')
            check(p['path'] in leaves, f'/provenance/{i}/path', 'unknown_attribute')
            covered.add(p['path'])
        check(set(leaves) <= covered, '/provenance', 'missing_provenance')
        missing = set(value['missing_info'])
        check(not missing & absent, '/confirmed_absent', 'conflicting_field_state')
        check(absent <= set(value['attributes']), '/confirmed_absent', 'unknown_field')
        for k, v in value['attributes'].items():
            if v is None or v == []:
                check(k in missing or k in absent, '/missing_info', 'unknown_field_not_declared')
            check(k not in absent or v is None or v == [], '/confirmed_absent', 'absent_field_has_value')
        check(missing <= set(value['attributes']), '/missing_info', 'unknown_field')
        check({q['field'] for q in value['clarification_questions']} == missing,
              '/clarification_questions', 'missing_question_or_unknown_field')
        for claim in value['attributes']['claims']:
            check(claim['status'] != 'supported' or bool(claim['evidence_refs']), '/attributes/claims', 'evidence_required')
    if kind in ('PromptSet', 'MeasurementConfig'):
        if brand is None:
            raise ContractError([dict(path='/brand_profile', code='snapshot_required')])
        validate_contract('BrandProfile', brand)
        check(value['brand_profile'] == ref(brand), '/brand_profile', 'version_mismatch')
    if kind == 'PromptSet':
        unique(value['prompts'], '/prompts')
        personas = {p['id'] for p in brand['attributes']['personas']}
        for i, p in enumerate(value['prompts']):
            check(p['topic'] in value['topics'], f'/prompts/{i}/topic', 'unknown_topic')
            check(p['persona'] in personas, f'/prompts/{i}/persona', 'unknown_persona')
            check(not p['mentions_brand'] or p['intent'] == 'navigational', f'/prompts/{i}', 'brand_intent')
    if kind == 'MeasurementConfig':
        if prompts is None:
            raise ContractError([dict(path='/prompt_set', code='snapshot_required')])
        validate_contract('PromptSet', prompts, brand=brand)
        check(value['prompt_set'] == ref(prompts), '/prompt_set', 'version_mismatch')
        check(set(value['prompt_ids']) <= {p['id'] for p in prompts['prompts']}, '/prompt_ids', 'unknown_prompt')
        before, after = value['corpora']['before'], value['corpora']['after']
        check(before['content_sha256'] != after['content_sha256'], '/corpora', 'identical_corpora')
        check(before['article_revisions'] == [] and bool(after['article_revisions']), '/corpora', 'article_isolation')
    if kind == 'MeasurementResult':
        if config is None:
            raise ContractError([dict(path='/config', code='snapshot_required')])
        validate_contract('MeasurementConfig', config, brand=brand, prompts=prompts)
        check(value['config'] == ref(config), '/config', 'version_mismatch')
        total = len(config['prompt_ids']) * config['repeats'] * 2
        progress = value['progress']
        check(progress['total'] == total and sum(progress[k] for k in ('succeeded', 'failed', 'pending')) == total,
              '/progress', 'invalid_totals')
        keys = [(t['prompt_id'], t['phase'], t['repeat']) for t in value['tasks']]
        check(len(set(keys)) == len(keys), '/tasks', 'duplicate_task')
        for t in value['tasks']:
            check(t['prompt_id'] in config['prompt_ids'] and t['repeat'] <= config['repeats'], '/tasks', 'unknown_task')
            response = t['response']
            check(t['status'] != 'succeeded' or (response is not None and bool(response['text'] or response['reference'])),
                  '/tasks/response', 'response_required')
            check(t['status'] != 'failed' or bool(t['errors']), '/tasks/errors', 'error_required')
            if response and response['text']:
                from hashlib import sha256
                check(sha256(response['text'].encode('utf-8')).hexdigest() == response['sha256'], '/tasks/response', 'hash_mismatch')
        for status in ('succeeded', 'failed'):
            check(progress[status] == sum(t['status'] == status for t in value['tasks']), '/progress', 'task_count_mismatch')
        check(value['status'] != 'completed' or (progress['pending'] == progress['failed'] == 0), '/status', 'incomplete_result')
        check(value['status'] != 'pending' or not value['tasks'], '/status', 'pending_has_tasks')
        for phase, metrics in value['metrics'].items():
            for name, stat in metrics.items():
                check(stat['n'] + stat['missing'] == total // 2, '/metrics', 'invalid_sample_count')
                check(stat['n'] <= sum(t['phase'] == phase and t['status'] == 'succeeded' and t['analysis_reference'] is not None for t in value['tasks']), '/metrics', 'analysis_required')
                check((stat['mean'] is None) == (stat['n'] == 0), '/metrics', 'undefined_mean')
                check((stat['std'] is None) == (stat['n'] < 2), '/metrics', 'undefined_sample_std')
                check((stat['unavailable_reason'] is not None) == (stat['missing'] > 0 or stat['n'] < 2), '/metrics', 'reason_required')
                limits = {'share_of_voice': (0, 100), 'sentiment': (-1, 1), 'prominence': (0, 1)}
                lo, hi = limits.get(name, (0, float('inf')))
                check(stat['mean'] is None or lo <= stat['mean'] <= hi, '/metrics/' + name, 'metric_range')
                if name == 'share_of_voice':
                    pooled = stat['pooled']
                    check(pooled['included'] + pooled['missing'] == total // 2,
                          '/metrics/share_of_voice/pooled', 'invalid_sample_count')
                    check(stat['n'] <= pooled['included'] <= sum(
                        t['phase'] == phase and t['status'] == 'succeeded' and t['analysis_reference'] is not None
                        for t in value['tasks']), '/metrics/share_of_voice/pooled', 'analysis_required')
                    counts = (pooled['brand_mentions'], pooled['competitor_mentions'])
                    check(all(c is None for c in counts) if pooled['included'] == 0 else all(c is not None for c in counts),
                          '/metrics/share_of_voice/pooled', 'invalid_mention_totals')
                    denominator = sum(counts) if all(c is not None for c in counts) else 0
                    check((stat['n'] == 0) == (denominator == 0),
                          '/metrics/share_of_voice/pooled', 'inconsistent_ratio_coverage')
                    if denominator == 0:
                        check(pooled['value'] is None, '/metrics/share_of_voice/pooled/value', 'zero_denominator')
                    else:
                        check(pooled['value'] is not None and math.isclose(
                            pooled['value'], 100 * counts[0] / denominator, rel_tol=1e-9, abs_tol=1e-9),
                            '/metrics/share_of_voice/pooled/value', 'ratio_mismatch')
        for key in USAGE['properties']:
            if key == 'currency':
                continue
            parts = [t['usage'][key] for t in value['tasks']]
            expected = None if None in parts else sum(parts)
            check(value['usage'][key] == expected, '/usage/' + key, 'usage_total_mismatch')
    if issues:
        raise ContractError(issues)
    return value


if __name__ == '__main__':
    target = Path(__file__).resolve().parents[2] / 'backend/assets/contracts/n2-b01'
    target.mkdir(parents=True, exist_ok=True)
    for name, schema in SCHEMAS.items():
        (target / f'{name}.schema.json').write_text(json.dumps(schema, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
