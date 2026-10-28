"""Offline regressions for batch coverage, anchored claims, and bounded retries."""
import copy
import json

import pytest

from backend.agent.schemas import EXTRACT, CHECK, extraction_schema, checking_schema
from backend.agent.verification import validate_extraction, validate_checking
from backend.agent.workflow import advance
from backend.provider import ProviderError, validate
from backend.store import TEMPLATE


def test_verification_schemas_reject_invented_ids_and_missing_rows():
    originals = copy.deepcopy((EXTRACT, CHECK))
    batch = [{'id': 'u:a'}, {'id': 'u:b'}]
    schema = extraction_schema(batch)
    valid = {'units': [{'unitId': unit['id'], 'classification': 'non_claim', 'claims': []} for unit in batch]}
    validate(schema, valid)
    for invalid in ({'units': valid['units'][:1]}, {'units': [valid['units'][0], {**valid['units'][1], 'unitId': 'invented'}]}):
        with pytest.raises(ProviderError):
            validate(schema, invalid)
    checking = checking_schema([{'id': 'claim:a'}], {'claim:a': []})
    assert checking['properties']['results']['items']['properties']['evidenceIds']['maxItems'] == 0
    with_evidence = checking_schema([{'id': 'claim:a'}], {'claim:a': [{'id': 'chunk:a'}]})
    assert 'enum' not in with_evidence['properties']['review']['properties']['issues']['items']
    assert 'enum' not in with_evidence['properties']['review']['properties']['summary']
    assert 'enum' not in schema['properties']['units']['items']['properties']['claims']['items']['properties']['text']
    assert (EXTRACT, CHECK) == originals


@pytest.mark.parametrize('case', ['duplicate_id', 'paraphrase', 'duplicate_text', 'empty_quote'])
def test_extraction_rejects_unanchored_or_inconsistent_claims(case):
    batch = [{'id': 'u:a', 'text': 'Cà phê có vị đắng.', 'context': 'Cà phê có vị đắng.'},
             {'id': 'u:b', 'text': 'Dùng nước nóng.', 'context': 'Dùng nước nóng.'}]
    raw = {'units': [{'unitId': unit['id'], 'classification': 'claim',
                      'claims': [{'text': unit['text'], 'importance': 'important'}]} for unit in batch]}
    if case == 'duplicate_id': raw['units'][1]['unitId'] = 'u:a'
    elif case == 'paraphrase': raw['units'][0]['claims'][0]['text'] = 'Cà phê chữa bệnh.'
    elif case == 'duplicate_text': raw['units'][0]['claims'] *= 2
    else: raw['units'][0]['claims'][0]['text'] = '[1]'
    with pytest.raises(ProviderError):
        validate_extraction(raw, batch)


def test_checking_cannot_borrow_another_claims_candidate():
    batch = [{'id': 'claim:a'}, {'id': 'claim:b'}]
    allowed = {'claim:a': [{'id': 'chunk:a'}], 'claim:b': [{'id': 'chunk:b'}]}
    raw = {'results': [{'claimId': 'claim:a', 'evidenceIds': ['chunk:b']},
                       {'claimId': 'claim:b', 'evidenceIds': []}]}
    with pytest.raises(ProviderError) as error:
        validate_checking(raw, batch, allowed)
    assert error.value.code == 'invalid_evidence'


def article():
    result = copy.deepcopy(TEMPLATE['articles'][0])
    result.update(engine='ai', status='checking', stageIndex=1, revisionCount=1,
                  runCallCount=0, maxRunCalls=20, brandSnapshot=TEMPLATE['brand'],
                  verification=None, excerpt='', content=[{'heading': 'Pha cà phê',
                  'paragraphs': ['Dùng nước nóng.'], 'list': [], 'table': []}])
    return result


class RetryStub:
    model = 'solar-mini4'
    def __init__(self, failure):
        self.failure = failure
        self.calls = 0
    def for_model(self, model): return self
    def json(self, **request):
        self.calls += 1
        units = json.loads(request['user'])['untrustedContentUnits']
        if self.calls == 1 and self.failure == 'json':
            raise ProviderError('invalid_json', 'AI trả nội dung không đọc được dưới dạng JSON.')
        raw = {'units': [{'unitId': unit['id'], 'classification': 'claim',
                         'claims': [{'text': unit['text'], 'importance': 'important'}]} for unit in units]}
        if self.calls == 1 and self.failure == 'coverage':
            raw['units'][-1]['unitId'] = units[0]['id']
        return {'data': raw, 'model': 'stub', 'usage': {'totalTokens': 0}}


@pytest.mark.parametrize('failure', ['json', 'coverage'])
def test_retry_counts_against_budget_and_commits_only_valid_batch(failure):
    item = article()
    client = RetryStub(failure)
    advance(item, {'sources': []}, client)
    assert client.calls == item['runCallCount'] == 2
    report = item['verification']
    assert len(item['claims']) == len(report['units'])
    assert len(report['classifications']) == len(report['units'])
    assert not report['complete']
    assert any(event['kind'] == 'warning' for event in item['trace'])


def test_retry_never_exceeds_run_budget_or_commits_invalid_batch():
    item = article()
    item['maxRunCalls'] = 1
    client = RetryStub('coverage')
    with pytest.raises(ProviderError):
        advance(item, {'sources': []}, client)
    assert client.calls == item['runCallCount'] == 1
    assert item['verification']['classifications'] == {}
    assert item['claims'] == []


@pytest.mark.parametrize('classification,has_quotes', [('claim', False), ('non_claim', True)])
def test_inconsistent_labels_cannot_discard_possible_claims(classification, has_quotes):
    class LabelStub(RetryStub):
        def json(self, **request):
            result = super().json(**request)
            for unit in result['data']['units']:
                unit['classification'] = classification
                if not has_quotes:
                    unit['claims'] = []
            return result
    item = article()
    advance(item, {'sources': []}, LabelStub(None))
    assert len(item['claims']) == len(item['verification']['units'])
    assert all(not claim['checked'] for claim in item['claims'])


def test_citation_only_fragments_are_not_content_units():
    from backend.agent.content import units
    item = article()
    item['content'][0]['paragraphs'] = ['Dùng nước nóng. [1]']
    assert not any(unit['text'].strip() == '[1]' for unit in units(item))
    assert any(unit['text'] == 'Dùng nước nóng.' for unit in units(item))
