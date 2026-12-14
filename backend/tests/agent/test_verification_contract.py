"""Offline regressions for batch coverage, anchored claims, and bounded retries."""
import copy
import json

import pytest

from backend.agent.schemas import EXTRACT, CHECK, extraction_schema, checking_schema
from backend.agent.verification import anchor_extraction, validate_checking
from backend.agent.workflow import advance
from backend.contracts.llm_contracts import ProviderError, validate
from backend.core.fixtures import TEMPLATE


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
def test_extraction_requires_matching_ids_and_replaces_invalid_quotes(case):
    batch = [{'id': 'u:a', 'text': 'Cà phê có vị đắng.', 'context': 'Cà phê có vị đắng.', 'category': 'paragraph'},
             {'id': 'u:b', 'text': 'Dùng nước nóng.', 'context': 'Dùng nước nóng.', 'category': 'paragraph'}]
    raw = {'units': [{'unitId': unit['id'], 'classification': 'claim',
                      'claims': [{'text': unit['text'], 'importance': 'important'}]} for unit in batch]}
    if case == 'duplicate_id': raw['units'][1]['unitId'] = 'u:a'
    elif case == 'paraphrase': raw['units'][0]['claims'][0]['text'] = 'Cà phê chữa bệnh.'
    elif case == 'duplicate_text': raw['units'][0]['claims'] *= 2
    else: raw['units'][0]['claims'][0]['text'] = '[1]'
    if case == 'duplicate_id':
        with pytest.raises(ProviderError):
            anchor_extraction(raw, batch)
    else:
        assert anchor_extraction(raw, batch) == 1
        assert raw['units'][0]['claims'] == [{'text': batch[0]['text'], 'importance': 'important'}]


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
    item['stageBudgets'] = {'verification': {'limit': 1, 'calls': 0, 'retries': 0, 'fallbacks': 0}}
    client = RetryStub('coverage')
    with pytest.raises(ProviderError) as error:
        advance(item, {'sources': []}, client)
    assert error.value.code == 'run_budget'
    assert item['stageBudgets']['verification']['calls'] == 1
    assert client.calls == item['runCallCount'] == 1
    assert item['verification']['classifications'] == {}
    assert item['claims'] == []


def test_repeated_duplicate_unit_uses_unchecked_original_sentences():
    class DuplicateStub(RetryStub):
        def json(self, **request):
            result = super().json(**request)
            rows = result['data']['units']
            rows[-1]['unitId'] = rows[0]['unitId']
            return result

    item = article()
    client = DuplicateStub(None)
    advance(item, {'sources': []}, client)
    report = item['verification']
    assert client.calls == 2
    assert set(report['classifications']) == {unit['id'] for unit in report['units']}
    assert [c['text'] for c in item['claims']] == [unit['text'] for unit in report['units']]
    assert all(not c['checked'] for c in item['claims'])


def test_fact_check_splits_truncated_group_and_preserves_pending_claims():
    from backend.agent.verification import advance_verification

    item = article()
    advance(item, {'sources': []}, RetryStub(None))
    batches = []

    def check(_node, _prompt, data, _schema, _name, _limit, *, validate_output):
        ids = [claim['claimId'] for claim in data['untrustedClaims']]
        batches.append(ids)
        if len(ids) > 1:
            raise ProviderError('token_limit', 'Câu trả lời bị cắt.')
        output = {'results': [{'claimId': ids[0], 'evidenceIds': [], 'verdict': 'unverifiable',
                               'checks': {}, 'explanation': 'Chưa tìm thấy nguồn.'}],
                  'review': {'score': 0, 'summary': 'Còn câu cần xử lý.', 'issues': []}}
        validate_output(output)
        return output

    assert not advance_verification(item, check, 20)
    assert len(batches[0]) == len(item['claims']) == 3
    assert batches[1] == batches[0][:1]
    assert [claim['checked'] for claim in item['claims']] == [True, False, False]


def test_verification_survives_postgres_json_object_key_reordering():
    item = article()
    item['evidenceSources'] = [{'id': 'source', 'chunks': [{'quote': 'Dùng nước nóng.', 'id': 'chunk'}]}]
    original = RetryStub(None)
    advance(item, {'sources': []}, original)

    # JSONB may return nested object keys in a different order from insertion.
    reloaded = json.loads(json.dumps(item, sort_keys=True))
    assert item['verification']['contentHash'] == reloaded['verification']['contentHash']
    from backend.agent.content import content_hash, evidence_hash
    assert content_hash(reloaded) == item['verification']['contentHash']
    assert evidence_hash(reloaded) == item['verification']['evidenceHash']

    reloaded['content'][0]['paragraphs'][0] = 'Dùng nước lạnh.'
    with pytest.raises(ProviderError) as error:
        advance(reloaded, {'sources': []}, original)
    assert error.value.code == 'stale_verification'
    assert original.calls == 1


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
