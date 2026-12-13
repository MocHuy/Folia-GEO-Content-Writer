"""Runtime model output contracts, separate from evaluator answer keys."""
import copy
import json
from ..paths import ROOT

SCHEMAS = json.loads((ROOT / 'data/runtime/output-schemas.json').read_text(encoding='utf-8-sig'))

STR = {'type': 'string', 'minLength': 1}

STRINGS = {'type': 'array', 'items': {'type': 'string'}}

def obj(props):
    return {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}

EXTRACT = obj({'units': {'type': 'array', 'items': obj({'unitId': STR, 'classification': {'enum': ['claim', 'non_claim']}, 'claims': {'type': 'array', 'maxItems': 32, 'items': obj({'text': STR, 'importance': {'enum': ['important', 'minor']}})}})}})

CHECK = obj({'results': {'type': 'array', 'items': obj({'claimId': STR, 'verdict': {'enum': ['supported', 'contradicted', 'unverifiable']}, 'evidenceIds': STRINGS, 'checks': obj({k: {'type': 'boolean'} for k in ['subject', 'predicate', 'quantity', 'scope']}), 'explanation': STR})}, 'review': obj({'score': {'type': 'integer', 'minimum': 0, 'maximum': 100}, 'summary': STR, 'issues': STRINGS})})
CHECK['properties']['results']['items']['properties']['assessments'] = {
    'type': 'array', 'maxItems': 6, 'items': obj({
        'evidenceId': STR, 'relation': {'type': 'string', 'enum': ['entails', 'refutes', 'neutral']},
        'checks': obj({k: {'type': 'boolean'} for k in ['subject', 'predicate', 'quantity', 'scope']}),
        'currency': {'type': 'string', 'enum': ['pass', 'fail', 'unknown']}, 'reason': STR,
    })}


def extraction_schema(batch):
    schema = copy.deepcopy(EXTRACT)
    rows = schema['properties']['units']
    rows.update(minItems=len(batch), maxItems=len(batch))
    rows['items']['properties']['unitId'] = {**STR, 'enum': [unit['id'] for unit in batch]}
    rows['items']['properties']['classification']['type'] = 'string'
    rows['items']['properties']['claims']['items']['properties']['importance']['type'] = 'string'
    return schema


def checking_schema(batch, allowed):
    schema = copy.deepcopy(CHECK)
    rows = schema['properties']['results']
    rows.update(minItems=len(batch), maxItems=len(batch))
    props = rows['items']['properties']
    props['claimId'] = {**STR, 'enum': [claim['id'] for claim in batch]}
    props['verdict']['type'] = 'string'
    evidence_ids = list(dict.fromkeys(chunk['id'] for chunks in allowed.values() for chunk in chunks))
    props['evidenceIds'] = {'type': 'array', 'items': {'type': 'string'}}
    props['assessments']['maxItems'] = max((len(chunks) for chunks in allowed.values()), default=0)
    if evidence_ids:
        props['evidenceIds']['items']['enum'] = evidence_ids
        props['evidenceIds']['maxItems'] = 6
    else:
        props['evidenceIds']['maxItems'] = 0
    props['assessments']['items']['properties']['evidenceId'] = copy.deepcopy(props['evidenceIds']['items'])
    if not evidence_ids:
        props['assessments']['maxItems'] = 0
    return schema
