import copy
import json

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend.agent.content import begin, content_hash, touch
from backend.domains.editorial.editor import JUDGE, RUBRIC, judge_schema, judgment_items, review_article, validate_judgment
from backend.agent.retrieval import POLICY
from backend.agent.workflow import advance
from backend.agent.writer import draft_snapshot, materialize_draft, model_context, outline_article, write_article
from backend.agent.writer_contracts import DRAFT, OUTLINE, draft_output, draft_request_schema, draft_schema, expand_draft, validate_draft, validate_outline
from backend.app import create_app
from backend.tools.demos.n4_demo import FixtureClient, run_demo, sample
from backend.domains.publishing.contracts import editor_gate_errors
from backend.storage.publication_repository import revision_data
from backend.contracts.llm_contracts import ProviderError, validate


def test_outline_and_draft_contracts_keep_prompt_ids_and_chunk_pairs():
    data = sample()
    assert validate_outline(data['outline'], data['outline']['target_prompts']) == data['outline']
    raw = data['draft']
    refs = [{'sourceId': data['sources'][0]['id'], 'chunkId': data['sources'][0]['chunks'][0]['id']}]
    raw['sections'][0]['paragraphs'][0]['citations'] = refs
    original = copy.deepcopy(DRAFT)
    validate_draft(raw, data['outline'], data['sources'])
    assert DRAFT == original
    result = materialize_draft(raw, data['sources'])
    assert result['citations'] == [{**refs[0], 'location': 'content.0.paragraphs.0'}]
    assert result['content'][0]['paragraphs'][0].endswith('[1]')
    raw['sections'][0]['paragraphs'][0]['citations'][0]['sourceId'] = 'invented'
    with pytest.raises(ProviderError):
        validate_draft(raw, data['outline'], data['sources'])


@pytest.mark.parametrize('length, valid', [(49, False), (50, True), (160, True), (167, False)])
def test_outline_and_writer_share_meta_description_limits(length, valid):
    data = sample()
    outline = data['outline']
    draft = draft_output(data['draft'])
    outline['meta_description'] = draft['meta_description'] = 'Pha trà ' + 'á' * (length - 8)
    validators = (
        lambda: validate_outline(outline, outline['target_prompts']),
        lambda: expand_draft(draft, outline, data['sources']),
    )
    for check in validators:
        if valid:
            check()
        else:
            with pytest.raises(ProviderError) as error:
                check()
            assert error.value.details[0]['path'] == 'meta_description'


def test_writer_can_edit_metadata_without_changing_section_identity():
    data = sample()
    original = copy.deepcopy(DRAFT)
    section = copy.deepcopy(data['outline']['sections'][0])
    section.update(id='second', heading='Mục tiếp theo', level=3, format='paragraph')
    data['outline']['sections'].append(section)
    response = draft_output(data['draft'])
    second = copy.deepcopy(response['sections']['prepare'])
    second['paragraphs'].insert(0, second.pop('answer_first'))
    second['heading'] = 'Mục tiếp theo đã sửa'
    response['sections'] = {'second': second, **response['sections']}
    response['title'] = 'Pha trà tại nhà bằng dụng cụ sẵn có'
    response['meta_description'] = 'Pha trà tại nhà theo hướng dẫn chuẩn bị dụng cụ và lựa chọn nguyên liệu phù hợp với khẩu vị của bạn.'
    response['sections']['prepare']['heading'] = 'Pha trà với cách chuẩn bị mới'
    result = expand_draft(response, data['outline'], data['sources'])
    assert [s['id'] for s in result['sections']] == ['prepare', 'second']
    assert result['sections'][1]['level'] == 3 and result['sections'][1]['heading'] == 'Mục tiếp theo đã sửa'
    assert result['title'] == response['title'] and result['meta_description'] == response['meta_description']
    assert result['sections'][0]['heading'] == response['sections']['prepare']['heading']
    assert result['primary_keyword'] == data['outline']['primary_keyword']
    assert result['faq'][0]['question'] == data['outline']['faq'][0]['question']
    from backend.agent.writer_contracts import _norm_block
    answer = response['sections']['prepare']['answer_first']
    assert result['sections'][0]['paragraphs'] == [answer] + [p for p in response['sections']['prepare']['paragraphs']
                                                          if _norm_block(p['text']) != _norm_block(answer['text'])]
    assert DRAFT == original


@pytest.mark.parametrize('case', ['missing', 'extra', 'empty', 'unknown_chunk'])
def test_writer_response_cannot_fill_or_drop_sections(case):
    data = sample()
    response = draft_output(data['draft'])
    if case == 'missing':
        response['sections'].pop('prepare')
    elif case == 'extra':
        response['sections']['extra'] = copy.deepcopy(response['sections']['prepare'])
    elif case == 'empty':
        response['sections']['prepare']['answer_first']['text'] = ''
    else:
        response['excerpt']['citations'] = [{'sourceId': 'tea-guide', 'chunkId': 'invented'}]
    with pytest.raises(ProviderError):
        expand_draft(response, data['outline'], data['sources'])


@pytest.mark.parametrize('count', [2, 4])
def test_writer_rejects_repeated_or_excess_citations(count):
    data = sample()
    source = data['sources'][0]
    chunk_id = source['chunks'][0]['id']
    refs = [{'sourceId': source['id'], 'chunkId': chunk_id}] * count
    if count == 4:
        source['chunks'] = [{**source['chunks'][0], 'id': f'{chunk_id}-{i}'} for i in range(count)]
        refs = [{'sourceId': source['id'], 'chunkId': chunk['id']} for chunk in source['chunks']]
    response = draft_output(data['draft'])
    response['excerpt']['citations'] = refs
    with pytest.raises(ProviderError) as error:
        expand_draft(response, data['outline'], data['sources'])
    assert any(item['rule'] == ('uniqueItems' if count == 2 else 'maxItems')
               for item in error.value.details)


def test_editor_response_binds_rule_ids_and_locations_without_changing_verdicts():
    article = run_demo()
    schema = judge_schema(article)
    raw = FixtureClient().json(name='geo_editor', schema=schema)['data']
    raw['reviews']['geo-direct-answer'].update(passed=False, location='content.0.paragraphs.0',
                                               message='Chưa trả lời trực tiếp.', suggestion='Đưa câu trả lời lên đầu.')
    items = judgment_items(raw, article)
    validate_judgment(items, article)
    assert [i['rule_id'] for i in items['items']] == list(RUBRIC)
    assert not items['items'][0]['passed']
    assert 'content.0.paragraphs.0' in schema['properties']['reviews']['properties']['geo-direct-answer']['properties']['location']['enum']
    duplicated = copy.deepcopy(items)
    duplicated['items'][1]['rule_id'] = duplicated['items'][0]['rule_id']
    with pytest.raises(ProviderError):
        validate_judgment(duplicated, article)


def test_writer_retry_keeps_rejected_output_and_specific_schema_errors():
    article = run_demo()
    article.update(stageIndex=0, status='writing', runCallCount=0, maxRunCalls=3, writerTrace=[])
    class Client(FixtureClient):
        calls = 0
        def for_model(self, model): return self
        def json(self, **request):
            self.calls += 1
            result = super().json(**request)
            if self.calls == 1:
                result['data']['sections'].pop('prepare')
            else:
                feedback = json.loads(request['user'])['repair']
                assert any(error['path'] == 'sections' and error['rule'] == 'required' for error in feedback['errors'])
                assert json.loads(feedback['previous_output'])['sections'] == {}
            return result
    advance(article, {'sources': article['evidenceSources']}, Client())
    assert article['stageIndex'] == 1 and article['runCallCount'] == 2
    assert article['writerTrace'][0]['output']['sections'] == {}
    assert article['writerTrace'][0]['schemaErrors']
    assert article['content'][0]['id'] == 'prepare'


@pytest.mark.parametrize('case', ['single', 'batch', 'mixed_errors', 'ungrounded_repair', 'repair_limit', 'run_budget'])
def test_writer_repairs_only_meta_description_and_revalidates_draft(case):
    import httpx
    from backend.llm.client import Client

    article = run_demo()
    article.update(engine='ai', model='solar-pro4', stageIndex=0, status='writing', runCallCount=0,
                   maxRunCalls=1 if case == 'run_budget' else 5, writerTrace=[])
    data = sample()
    valid = draft_output(data['draft'])
    source = data['sources'][0]
    ref = {'sourceId': source['id'], 'chunkId': source['chunks'][0]['id']}
    valid['sections']['prepare']['answer_first']['citations'] = [ref]
    article['outline']['meta_description'] = 'á' * 167  # Legacy saved outline.
    if case == 'batch':
        article['writerBatchSize'] = 1
        article['outline']['sections'].append({**article['outline']['sections'][0], 'id': 'second',
                                               'heading': 'Mục tiếp theo', 'level': 3, 'format': 'paragraph'})
        second = copy.deepcopy(valid['sections']['prepare'])
        second['paragraphs'].insert(0, second.pop('answer_first'))
        valid['sections']['second'] = second
    requests = []

    def handle(request):
        body = json.loads(request.content)
        contract = body['response_format']['json_schema']
        name, schema = contract['name'], contract['schema']
        payload = json.loads(body['messages'][-1]['content'])
        requests.append(name)
        if name == 'geo_extract_claims':
            result = {'units': [{'unitId': u['id'], 'classification': 'non_claim', 'claims': []}
                                for u in payload['untrustedContentUnits']]}
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(result)}}]})
        if name == 'geo_draft_meta_repair':
            assert list(schema['properties']) == ['meta_description']
            assert set(payload) == {'title', 'meta_description', 'primary_keyword'}
            assert len(payload['meta_description']) == 167
            meta = ('á' * 167 if case == 'repair_limit' else
                    valid['meta_description'] + ' Dùng 250 ml.' if case == 'ungrounded_repair' else
                    valid['meta_description'])
            result = {'meta_description': meta}
        else:
            result = {key: copy.deepcopy(valid[key]) for key in schema['properties']}
            section_ids = schema['properties']['sections']['properties']
            result['sections'] = {key: result['sections'][key] for key in section_ids}
            if len(requests) == 1:
                result['meta_description'] = article['outline']['meta_description']
                if case == 'mixed_errors':
                    result['sections'] = {}
            if case == 'ungrounded_repair' and len(requests) == 3:
                assert payload['repair']['errors'][0]['rule'] == 'numeric_evidence'
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(result)}}]})

    client = Client('stub', 'solar-pro4', 'https://api.upstage.ai/v1', httpx.MockTransport(handle))
    before = copy.deepcopy(article['content'])
    if case in ('run_budget', 'repair_limit'):
        with pytest.raises(ProviderError) as error:
            advance(article, {'sources': article['evidenceSources']}, client)
        assert error.value.code == 'invalid_output'
        assert requests == (['geo_draft'] if case == 'run_budget' else
                            ['geo_draft', 'geo_draft_meta_repair', 'geo_draft_meta_repair'])
        assert article['content'] == before and article['stageIndex'] == 0
    else:
        advance(article, {'sources': article['evidenceSources']}, client)
        assert [name for name in requests if name.startswith('geo_draft')] == {
            'batch': ['geo_draft_batch_1', 'geo_draft_meta_repair', 'geo_draft_batch_2'],
            'single': ['geo_draft', 'geo_draft_meta_repair'],
            'mixed_errors': ['geo_draft', 'geo_draft'],
            'ungrounded_repair': ['geo_draft', 'geo_draft_meta_repair', 'geo_draft'],
        }[case]
        assert article['stageIndex'] == 1 and article['metaDescription'] == valid['meta_description']
        assert article['citations'] == [
            {**ref, 'location': f'content.{i}.paragraphs.0'} for i in range(2 if case == 'batch' else 1)
        ]
        rendered = materialize_draft(expand_draft(valid, article['outline'], article['evidenceSources']),
                                    article['evidenceSources'])
        assert article['content'] == rendered['content'] and article['excerpt'] == rendered['excerpt']
    assert article['runCallCount'] == len(requests)


def test_revision_receives_current_draft_and_repairs_metadata_without_losing_references():
    article = run_demo()
    source = article['evidenceSources'][0]
    ref = {'sourceId': source['id'], 'chunkId': source['chunks'][0]['id']}
    article.update(title='Hướng dẫn đồ uống tại nhà', metaDescription='Hướng dẫn chuẩn bị dụng cụ và nguyên liệu phù hợp với thói quen của bạn.')
    article['content'][0]['heading'] = 'Chuẩn bị dụng cụ'
    article['content'][0]['paragraphs'][0] = 'Bạn cần làm sạch dụng cụ trước khi dùng. [1]'
    article['content'][0]['paragraphs'][1] = 'Dùng 250 ml nước.'
    article['citations'] = [{**ref, 'location': 'content.0.paragraphs.0'}]
    touch(article)
    report, validation = review_article(article, call_fixture)
    assert report['verdict'] == 'revise'
    article.update(writerFeedback=report, writerValidation=validation)
    before = copy.deepcopy(article)

    def repair(node, system, payload, schema, name, max_tokens, validate_output=None):
        snapshot = payload['current_draft']
        assert snapshot['title'] == before['title']
        assert snapshot['sections']['prepare']['heading'] == 'Chuẩn bị dụng cụ'
        assert snapshot['sections']['prepare']['answer_first']['citations'] == [ref]
        assert payload['current_revision']['contentHash'] == before['contentHash']
        assert payload['location_map']['content.0.heading'] == 'sections.prepare.heading'
        assert payload['location_map']['content.0.paragraphs.1'] == 'sections.prepare.paragraphs.0.text'
        assert payload['numeric_data_available'] is False
        raw = draft_output(sample()['draft'])
        raw['sections']['prepare']['answer_first']['citations'] = [ref]
        raw['missing_info'] = ['Chưa có hướng dẫn định lượng của nguyên liệu.']
        validate(schema, raw)
        validate_output(raw)
        return raw

    write_article(article, repair)
    assert article['content'][0]['id'] == before['content'][0]['id']
    assert article['content'][0]['heading'] != before['content'][0]['heading']
    assert article['title'] != before['title'] and article['metaDescription'] != before['metaDescription']
    assert article['contentVersion'] > before['contentVersion']
    assert article['outline'] == before['outline']
    assert article['citations'][0] == {**ref, 'location': 'content.0.paragraphs.0'}
    assert not article.get('editorReview') and article['verification'] is None
    assert article['writerMissingInfo'] == ['Chưa có hướng dẫn định lượng của nguyên liệu.']
    corrected, _ = review_article(article, call_fixture)
    assert corrected['verdict'] == 'pass'


def test_snapshot_rebuilds_the_current_article_and_keeps_faq_ids_when_reordered():
    article = run_demo()
    snapshot = draft_snapshot(article)
    raw = expand_draft(snapshot['draft'], article['outline'], article['evidenceSources'])
    restored = materialize_draft(raw, article['evidenceSources'])
    assert restored['content'] == article['content'] and restored['faq'] == article['faq']
    first, second = article['content'][-4], article['content'][-3]
    article['content'][-4], article['content'][-3] = second, first
    assert draft_snapshot(article)['draft']['faq'] == snapshot['draft']['faq']
    article['content'][0]['paragraphs'] = []
    assert draft_snapshot(article)['draft']['sections']['prepare']['answer_first']['text'] == ''


@pytest.mark.parametrize('location', ['paragraph', 'heading', 'faq'])
def test_writer_cannot_invent_numbers_when_evidence_has_none(location):
    data = sample()
    raw = draft_output(data['draft'])
    if location == 'paragraph':
        raw['sections']['prepare']['paragraphs'][0]['text'] = 'Dùng 250 ml nước.'
    elif location == 'heading':
        raw['sections']['prepare']['heading'] = 'Pha trà trong 5 phút'
    else:
        raw['faq']['faq-1']['text'] = 'Chờ 5 phút.'
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'])
    assert error.value.details[0]['rule'] == 'numeric_evidence'


def test_numeric_guard_ignores_link_urls_and_does_not_replace_fact_checking():
    data = sample()
    raw = draft_output(data['draft'])
    raw['sections']['prepare']['list'] = [{'text': 'Xem [hướng dẫn](/articles/1234).', 'citations': []}]
    assert expand_draft(raw, data['outline'], data['sources'])
    raw['sections']['prepare']['paragraphs'][0]['text'] = 'Dùng 250 ml nước.'
    data['sources'][0]['chunks'][0]['quote'] += ' Mẫu hướng dẫn dùng 250 ml nước.'
    expanded = expand_draft(raw, data['outline'], data['sources'])
    article = {**run_demo(), **materialize_draft(expanded, data['sources'])}
    from backend.domains.editorial.validators import validate_article
    assert 'geo-number-citation' in {i['rule_id'] for i in validate_article(article)['issues']}


def test_long_answer_first_becomes_an_editorial_finding():
    from backend.domains.editorial.validators import validate_article

    data = sample()
    raw = draft_output(data['draft'])
    answer = ('trà ' * 61).strip()
    raw['sections']['prepare']['answer_first']['text'] = answer
    expanded = expand_draft(raw, data['outline'], data['sources'])
    assert expanded['sections'][0]['paragraphs'][0]['text'] == answer
    article = {**run_demo(), **materialize_draft(expanded, data['sources'])}
    assert any(i['rule_id'] == 'geo-answer-first' for i in validate_article(article)['issues'])

def numeric_case(*tiers):
    """Web sources of the given tiers, each quoting the number; the draft cites all of them."""
    data = sample()
    first = data['sources'][0]
    first.update(domain='blog-0.example', trustTier=tiers[0], origin='web')
    first['chunks'][0]['quote'] += ' Pha 250 ml nước.'
    for i, tier in enumerate(tiers[1:], 1):
        extra = copy.deepcopy(first)
        extra.update(id=f'extra-{i}', domain=f'blog-{i}.example', trustTier=tier, snapshotId=f'snapshot-{i}')
        extra['chunks'][0].update(id=f'extra-chunk-{i}', sourceId=extra['id'])
        data['sources'].append(extra)
    raw = draft_output(data['draft'])
    raw['sections']['prepare']['paragraphs'][0] = {
        'text': 'Dùng 250 ml nước.',
        'citations': [{'sourceId': s['id'], 'chunkId': s['chunks'][0]['id']} for s in data['sources']]}
    return data, raw


@pytest.mark.parametrize('tiers, passes', [
    (('C',), False), (('B',), False), (('C', 'B'), False), (('B', 'C'), False),
    (('A',), True), (('B', 'B'), True), (('C', 'A'), True)])
def test_writer_numbers_need_tier_a_or_two_independent_tier_b_citations(tiers, passes):
    data, raw = numeric_case(*tiers)
    gaps = [{'text': 'Dùng 250 ml nước.', 'abstainReason': 'tier_insufficient', 'verdict': 'unverifiable'}]
    if passes:
        assert expand_draft(raw, data['outline'], data['sources'], gaps)
        return
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'], gaps)
    assert error.value.details[0]['rule'] == 'numeric_tier'
    assert error.value.details[0]['path'] == 'sections.prepare.paragraphs.0.text'
    assert 'bỏ hẳn con số' in error.value.details[0]['expected']


def test_writer_numeric_tier_guard_ignores_sentences_without_digits():
    data, raw = numeric_case('C')
    raw['sections']['prepare']['paragraphs'][0] = {'text': 'Dùng nước vừa đủ.', 'citations': []}
    assert expand_draft(raw, data['outline'], data['sources'])


def test_excerpt_may_not_copy_a_body_sentence():
    data = sample()
    raw = draft_output(data['draft'])
    copied = raw['sections']['prepare']['answer_first']['text']
    raw['excerpt']['text'] = copied
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'])
    assert error.value.details[0]['rule'] == 'excerpt_duplicate'
    raw['excerpt']['text'] = 'Bài gợi ý cách chọn cốc và chuẩn bị dụng cụ gọn gàng.'
    assert expand_draft(raw, data['outline'], data['sources'])


def test_repair_ignores_cited_tier_a_without_the_number_even_in_faq():
    data, raw = numeric_case('A')
    block = raw['sections']['prepare']['paragraphs'][0]
    raw['faq']['faq-2'].update(text='Có thể dùng khoảng 250 ml nước.', citations=block['citations'])
    block['text'] = 'Chọn lượng nước theo khẩu vị.'
    data['sources'][0]['chunks'][0]['quote'] = 'Có thể dùng 100 ml.'
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'], [{'text': 'Dùng 250 ml.', 'abstainReason': 'tier_insufficient'}])
    assert error.value.details[0]['path'] == 'faq.faq-2.text'


def test_repair_blocks_only_the_restated_quantity_not_other_sentences_with_the_same_number():
    data, raw = numeric_case('C')
    paragraph = raw['sections']['prepare']['paragraphs'][0]
    gaps = [{'text': 'Nắng gắt trên 250 độ làm cháy lá.', 'abstainReason': 'tier_insufficient', 'verdict': 'unverifiable'}]
    # A different statement that happens to reuse the number is not the rejected claim.
    assert expand_draft(raw, data['outline'], data['sources'], gaps)
    # The rejected quantity returns with a hedge: still blocked, and the model is shown the sentence.
    gaps = [{'text': 'Dùng 250 ml nước.', 'abstainReason': 'tier_insufficient', 'verdict': 'unverifiable'}]
    paragraph['text'] = 'Có thể dùng khoảng 250 ml nước, tùy khẩu vị.'
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'], gaps)
    assert error.value.details[0]['rule'] == 'numeric_tier'
    assert 'Có thể dùng khoảng 250 ml nước' in error.value.details[0]['expected']
    # Dropping the number resolves it.
    paragraph['text'] = 'Dùng lượng nước vừa đủ theo khẩu vị.'
    assert expand_draft(raw, data['outline'], data['sources'], gaps)


def batched_repair_case(path, number_in):
    """Two one-section batches; an open claim at `path`; `number_in` is the section that restates it."""
    article = run_demo()
    source = article['evidenceSources'][0]
    source.update(domain='blog.example', trustTier='C', origin='web')
    source['chunks'][0]['quote'] += ' Pha 250 ml nước.'
    ref = {'sourceId': source['id'], 'chunkId': source['chunks'][0]['id']}
    article['outline']['sections'].append({**article['outline']['sections'][0], 'id': 'second',
                                           'heading': 'Mục tiếp theo', 'level': 3, 'format': 'paragraph'})
    article['content'].insert(1, {'id': 'second', 'heading': 'Mục tiếp theo', 'level': 3, 'paragraphs': ['x'],
                                  'list': [], 'table': [], 'targetPromptIds': []})
    article['claims'] = [{'id': 'c1', 'text': 'Dùng 250 ml nước.', 'verdict': 'unverifiable',
                          'abstainReason': 'tier_insufficient', 'location': {'path': path}}]
    article['writerBatchSize'] = 1
    valid = draft_output(sample()['draft'])
    second = copy.deepcopy(valid['sections']['prepare'])
    second['paragraphs'].insert(0, second.pop('answer_first'))
    valid['sections']['second'] = second
    valid['sections'][number_in]['paragraphs'] = [{'text': 'Dùng 250 ml nước.', 'citations': [ref]}]

    def call(node, system, payload, schema, name, max_tokens, validate_output=None):
        result = {key: copy.deepcopy(valid[key]) for key in schema['properties']}
        ids = schema['properties']['sections']['properties']
        result['sections'] = {key: result['sections'][key] for key in ids}
        validate(schema, result)
        validate_output(result)
        return result
    return article, call


@pytest.mark.parametrize('path, section', [
    ('content.0.paragraphs.1', 'prepare'), ('excerpt', 'prepare'), ('content.1.paragraphs.0', 'second')])
def test_batch_that_owns_the_open_claim_cannot_restate_the_quantity(path, section):
    article, call = batched_repair_case(path, section)
    with pytest.raises(ProviderError) as error:
        write_article(article, call)
    assert error.value.details[0]['rule'] == 'numeric_tier'
    assert error.value.details[0]['path'].startswith(f'sections.{section}.')


@pytest.mark.parametrize('path, section', [
    ('content.0.paragraphs.1', 'second'), ('excerpt', 'second'), ('content.1.paragraphs.0', 'prepare')])
def test_other_batches_may_reuse_the_number_and_final_assembly_does_not_recheck(path, section):
    article, call = batched_repair_case(path, section)
    write_article(article, call)
    body = [p for s in article['content'] if s['id'] == section for p in s['paragraphs']]
    assert any(p.startswith('Dùng 250 ml nước.') for p in body)


def test_numeric_guard_does_not_trust_quarantined_chunks():
    data = sample()
    source = copy.deepcopy(data['sources'][0])
    source['id'] = 'quarantined'
    source['chunks'][0].update(id='quarantined-chunk', quote='Dùng 250 ml nước.', security={'suspicious': True})
    data['sources'].append(source)
    raw = draft_output(data['draft'])
    raw['sections']['prepare']['answer_first']['text'] = 'Dùng 250 ml nước.'
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'])
    assert error.value.details[0]['rule'] == 'numeric_evidence'


@pytest.mark.parametrize('brand', [
    {'name': 'Hiên Trà', 'voice': 'Gần gũi, xưng mình - bạn.', 'pronouns': 'mình - bạn', 'forbidden': ''},
    {'name': 'Mộc Xưởng', 'voice': 'Trang trọng, xưng chúng tôi - quý khách.', 'pronouns': 'chúng tôi - quý khách', 'forbidden': ''},
])
def test_writer_uses_the_supplied_brand_without_waiting_for_n2(brand):
    article = run_demo()
    article['brandSnapshot'] = brand

    def call(node, system, payload, schema, name, max_tokens, validate_output=None):
        assert payload['brand'] == brand
        raw = draft_output(sample()['draft'])
        if brand['name'] == 'Mộc Xưởng':
            def replace(node):
                if isinstance(node, dict):
                    for key, value in node.items():
                        if key in {'text', 'title', 'meta_description', 'heading', 'question'}:
                            node[key] = value.replace('mình', 'chúng tôi').replace('bạn', 'quý khách').replace('Bạn', 'Quý khách')
                        else:
                            replace(value)
                elif isinstance(node, list):
                    for value in node:
                        replace(value)
            replace(raw)
        validate(schema, raw)
        validate_output(raw)
        return raw

    write_article(article, call)
    from backend.domains.editorial.validators import validate_article
    assert 'brand-pronouns' not in {i['rule_id'] for i in validate_article(article)['issues']}


@pytest.mark.parametrize('case', ['missing', 'prompts', 'duplicate', 'unknown', 'level'])
def test_outline_rejects_invalid_contract(case):
    data = sample()
    outline = data['outline']
    if case == 'missing':
        outline.pop('meta_description')
    elif case == 'prompts':
        outline['target_prompts'][0]['text'] = 'Đã bị đổi'
    elif case == 'duplicate':
        outline['sections'].append(copy.deepcopy(outline['sections'][0]))
    elif case == 'unknown':
        outline['sections'][0]['target_prompt_ids'] = ['invented']
    else:
        outline['sections'][0]['level'] = 3
    with pytest.raises(ProviderError):
        validate_outline(outline, sample()['outline']['target_prompts'])


def test_draft_rejects_wrong_source_chunk_pair():
    data = sample()
    other = copy.deepcopy(data['sources'][0])
    other['id'] = 'second'
    other['chunks'][0]['id'] = 'second-chunk'
    data['sources'].append(other)
    data['draft']['excerpt']['citations'] = [{'sourceId': 'second', 'chunkId': data['sources'][0]['chunks'][0]['id']}]
    validate(draft_schema(data['sources']), data['draft'])
    with pytest.raises(ProviderError):
        validate_draft(data['draft'], data['outline'], data['sources'])


def test_demo_has_full_editor_and_n5_revision_contract():
    article = run_demo()
    report = article['editorReview']
    assert len(report['items']) >= 15
    assert {item['group'] for item in report['items']} == {'seo', 'geo', 'brand', 'compliance'}
    assert report['verdict'] == 'pass' and report['method'] == 'fixture'
    assert report['revisionId'] == revision_data(article, article['brandSnapshot'])['revisionId']
    assert editor_gate_errors(report, article, report['revisionId'], allow_fixture=True) == []
    article['engine'] = 'ai'
    assert editor_gate_errors(report, article, report['revisionId'])


def call_fixture(node, system, data, schema, name, max_tokens, validate_output=None):
    result = validate(schema, FixtureClient().json(name=name, schema=schema)['data'])
    if validate_output:
        validate_output(result)
    return result


def test_editor_reads_whole_article_without_mutation_or_batch_score():
    article = run_demo()
    article.update(score=1, review={'score': 1, 'summary': 'batch', 'issues': []})
    before = copy.deepcopy(article)
    report, _ = review_article(article, call_fixture)
    assert article == before
    assert report['score'] == 100 and report['verdict'] == 'pass'


@pytest.mark.parametrize('case', ['duplicate', 'location', 'suggestion', 'missing'])
def test_editor_rejects_invalid_judge(case):
    article = run_demo()
    def call(node, system, data, schema, name, max_tokens, validate_output=None):
        raw = FixtureClient().json(name=name, schema=schema)['data']
        if case == 'duplicate':
            raw['reviews']['unknown-rule'] = copy.deepcopy(raw['reviews']['geo-direct-answer'])
        elif case == 'location':
            raw['reviews']['geo-direct-answer']['location'] = 'content.999.paragraphs.0'
        elif case == 'suggestion':
            raw['reviews']['geo-direct-answer']['passed'] = False
        else:
            raw['reviews'].pop('geo-direct-answer')
        validate(schema, raw)
        validate_output(raw)
        return raw
    with pytest.raises(ProviderError):
        review_article(article, call)


def test_compliance_failure_blocks_high_editor_score():
    article = run_demo()
    article['aiDisclosure'] = False
    report, _ = review_article(article, call_fixture)
    assert report['score'] > 80 and report['verdict'] == 'revise' and not report['compliance']


def test_editor_cannot_suggest_invented_quantities_when_sources_lack_them():
    article = run_demo()
    raw = FixtureClient().json(name='geo_editor')['data']
    raw['items'][0].update(passed=False, message='Thiếu dữ liệu nhiệt độ.', suggestion='Thêm nhiệt độ 80°C và ngâm 3 phút.')
    with pytest.raises(ProviderError) as error:
        validate_judgment(raw, article)
    assert error.value.details[0]['rule'] == 'grounded_feedback'
    raw['items'][0]['suggestion'] = 'Yêu cầu nguồn hướng dẫn nhiệt độ; không tự điền số liệu.'
    validate_judgment(raw, article)
    article['content'][0]['paragraphs'][0] = 'Pha ở 80°C.'
    raw['items'][0]['suggestion'] = 'Gỡ số liệu 80°C chưa có nguồn.'
    validate_judgment(raw, article)


def test_meta_prompt_and_citation_changes_invalidate_reports():
    for field, value in [('metaDescription', 'Meta mới'), ('targetPrompts', [{'id': 'new', 'text': 'Mới?'}]), ('citations', [{'sourceId': 'fake'}])]:
        article = run_demo()
        old = content_hash(article)
        article[field] = value
        touch(article)
        assert article['contentHash'] != old and 'editorReview' not in article


@pytest.mark.parametrize('failure', ['shape', 'mapping', 'meta_length'])
def test_outline_repairs_at_most_twice_and_records_trace(failure):
    data = sample()
    article = run_demo()
    # Resume after research: this scenario tests outline repairs, not source discovery.
    from backend.domains.knowledge.article_sources import attach
    from backend.domains.knowledge.source_retrieval import snapshot
    source = snapshot({**{k: v for k, v in data['sources'][0].items()
                           if k not in ('snapshotId', 'chunks', 'contentHash')},
                       'origin': 'web', 'originalUrl': 'https://example.org/tea'})
    article.update(stageIndex=-2, runCallCount=0, maxRunCalls=4, sourceIds=[],
                   evidenceSources=[], articleSources=[], writerTrace=[], researchMode='library')
    attach(article, source)
    class Client(FixtureClient):
        calls = 0
        outline_calls = 0
        def for_model(self, model): return self
        def json(self, **request):
            result = super().json(**request)
            if request['name'] != 'geo_outline':
                return result
            self.outline_calls += 1
            if self.outline_calls <= 2:
                if failure == 'shape':
                    result['data'].pop('meta_description')
                elif failure == 'meta_length':
                    result['data']['meta_description'] = result['data']['primary_keyword'] + ' á' * 167
                else:
                    result['data']['sections'][0]['target_prompt_ids'] = ['invented']
            return result
    client = Client()
    advance(article, {'sources': [source]}, client)
    assert article['stageIndex'] == 0 and client.outline_calls == 3
    attempts = [item for item in article['writerTrace'] if item['node'] == 'outline']
    assert [item['attempt'] for item in attempts] == [1, 2, 3]
    assert [item.get('error') for item in attempts] == ['invalid_output', 'invalid_output', None]


def test_library_sources_reach_outline_without_web_search_service():
    from backend.domains.knowledge.article_sources import attach
    from backend.domains.knowledge.source_retrieval import snapshot
    raw = {k: v for k, v in sample()['sources'][0].items()
           if k not in ('snapshotId', 'chunks', 'contentHash')}
    source = snapshot({**raw, 'origin': 'web', 'originalUrl': 'https://example.org/tea'})
    orphan = snapshot({**raw, 'id': 'other-article-source', 'origin': 'web',
                       'originalUrl': 'https://example.org/other'})
    article = run_demo()
    article.update(stageIndex=-1, runCallCount=0, maxRunCalls=8, researchMode='library',
                   sourceIds=[], evidenceSources=[], articleSources=[], writerTrace=[])
    attach(article, source)
    class Client(FixtureClient):
        def for_model(self, model): return self
    advance(article, {'sources': [source, orphan]}, Client(), research_client=None)
    assert article['stageIndex'] == 0
    assert article['sourceIds'] == [source['id']]
    assert validate_outline(article['outline'], article['targetPrompts'])
    assert not any(item.get('node') == 'web-search' for item in article['trace'])


def test_writer_api_validation_is_offline_and_editor_keeps_fact_check(tmp_path):
    app = create_app(tmp_path / 'n4.sqlite3', FixtureClient(), tick_seconds=100)
    article = run_demo()
    article.update(id='n4-api', engine='ai', status='review', model='solar-mini4')
    retained = copy.deepcopy(begin(article))
    store = app.state.store
    store.state['articles'].append(article)
    store.save()
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    assert client.post('/api/articles/n4-api/validate').status_code == 200
    assert client.post('/api/articles/n4-api/editor').status_code == 200
    assert article['verification'] == retained and article['stageIndex'] == 2
    client.post('/api/auth/login', json={'username': 'user2', 'password': '123'})
    assert client.post('/api/articles/n4-api/editor').status_code == 403


def test_schema_repair_stops_at_two_and_respects_budget():
    class InvalidClient(FixtureClient):
        calls = 0
        def for_model(self, model): return self
        def json(self, **request):
            self.calls += 1
            return {'data': {}, 'model': 'stub', 'usage': {}}
    for budget, expected in [(10, 3), (1, 1)]:
        article = run_demo()
        article.update(stageIndex=2, runCallCount=0, maxRunCalls=budget)
        client = InvalidClient()
        with pytest.raises(ProviderError):
            advance(article, {'sources': article['evidenceSources']}, client)
        assert client.calls == article['runCallCount'] == expected


def test_editor_writer_loop_stops_after_two_article_passes():
    article = run_demo()
    article.update(stageIndex=2, runCallCount=0, maxRunCalls=100, editorRevisionCount=0, revisionCount=0)
    class Client(FixtureClient):
        def for_model(self, model): return self
        def json(self, **request):
            result = super().json(**request)
            if request['name'] == 'geo_editor':
                result['data']['reviews']['geo-direct-answer'].update(passed=False, message='Trả lời chưa trực tiếp.', suggestion='Đưa câu trả lời lên đầu.')
            return result
    for round_number in range(2):
        advance(article, {'sources': article['evidenceSources']}, Client())
        assert article['writerHistory'][-1]['editorReview']['verdict'] == 'revise'
        if round_number < 1:
            assert article['stageIndex'] == 0 and article['writerFeedback']['items']
            article['stageIndex'] = 2
    assert article['editorRevisionCount'] == 1 and article['status'] == 'review'


def test_current_feedback_is_queued_together_for_writer(tmp_path):
    from backend.agent.content import begin

    app = create_app(tmp_path / 'feedback.sqlite3', FixtureClient(), tick_seconds=100)
    article = run_demo()
    article.update(id='feedback', engine='ai', status='review', verification=None)
    article['evidenceSources'][0].update(origin='web', originalUrl='https://example.org/tea')
    report = begin(article)
    report.update(complete=True, phase='complete')
    article['claims'] = [{'id': 'needs-source', 'checked': True, 'verdict': 'unverifiable'}]
    store = app.state.store
    store.state['articles'].append(article)
    store.save()
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    payload = {'kind': 'feedback', 'contentVersion': article['contentVersion'], 'contentHash': article['contentHash']}
    path = '/api/articles/feedback/revise'
    assert client.post(path, json={**payload, 'contentHash': 'stale'}).status_code == 409
    result = client.post(path, json=payload)
    assert result.status_code == 200
    resumed = result.json()
    assert resumed['status'] == 'writing' and resumed['contentHash'] == payload['contentHash']
    assert resumed['claims'][0]['id'] == 'needs-source'
    assert resumed['trace'][-1]['node'] == 'writer-revision'
    assert client.post(path, json=payload).status_code == 409


@pytest.mark.parametrize('recipient,node', [('research', 'research'), ('outline', 'outline'),
                                            ('check', 'fact-check'), ('editor', 'editor')])
def test_editorial_chat_routes_to_requested_agent_without_changing_draft(tmp_path, recipient, node):
    class ChatClient(FixtureClient):
        def for_model(self, model):
            return self

        def json(self, **request):
            assert request['name'] == 'geo_editorial_chat'
            assert json.loads(request['user'])['question'] == 'Có thể giải thích thêm không?'
            return {'data': {'reply': 'Mình đã xem lại thông tin trong bản hiện tại.'},
                    'model': self.model, 'usage': {}}

    app = create_app(tmp_path / 'agent-chat.sqlite3', ChatClient(), tick_seconds=100)
    article = run_demo()
    article.update(id='agent-chat', engine='ai', status='review')
    article['evidenceSources'][0].update(origin='web', originalUrl='https://example.org/tea')
    store = app.state.store
    store.state['articles'].append(article)
    store.save()
    original = copy.deepcopy(article['content'])
    client = TestClient(app, base_url='http://localhost')
    assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
    payload = {'kind': 'chat', 'note': 'Có thể giải thích thêm không?', 'recipient': recipient,
               'contentVersion': article['contentVersion'], 'contentHash': article['contentHash']}
    assert client.post('/api/articles/agent-chat/revise', json=payload).status_code == 200
    app.state.tick()
    assert article['status'] == 'review', article.get('lastError')
    assert article['content'] == original
    assert next(event for event in article['trace'] if event['node'] == 'editorial-chat')['recipient'] == recipient
    assert article['trace'][-1]['node'] == node and article['trace'][-1]['kind'] == 'chat-reply'


@pytest.mark.parametrize('section_count', [1, 20])
def test_edit_checks_version_and_updates_metadata_and_faq(tmp_path, section_count):
    app = create_app(tmp_path / 'edit.sqlite3', FixtureClient(), tick_seconds=100)
    article = run_demo()
    original = copy.deepcopy(article['content'][0])
    if section_count > 1:
        original['paragraphs'] = original['paragraphs'][:1]
    article['content'] = [{**copy.deepcopy(original), 'id': f'section-{i}'} for i in range(section_count)] + article['content'][1:]
    touch(article)
    article.update(engine='ai', status='review', model='solar-mini4')
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    payload = {'content': copy.deepcopy(article['content']), 'contentVersion': article['contentVersion'] - 1}
    url = '/api/articles/' + article['id'] + '/edit'
    assert client.post(url, json=payload).status_code == 409
    payload['contentVersion'] += 1
    payload['metaDescription'] = 'Pha trà với dụng cụ sẵn có và những lưu ý để điều chỉnh khẩu vị của bạn.'
    payload['content'][-1]['paragraphs'][0] = 'Bạn hãy thử thay đổi nguyên liệu phù hợp khẩu vị của mình.'
    old_hash = content_hash(article)
    response = client.post(url, json=payload)
    assert response.status_code == 200
    assert article['metaDescription'] == payload['metaDescription'] and content_hash(article) != old_hash
    assert article['faq'][-1]['answer'] == payload['content'][-1]['paragraphs'][0]
    assert not article.get('editorReview') and article['verification'] is None


def test_exported_contracts_and_samples_match():
    from pathlib import Path
    for name, schema in [('OutlinePlan', OUTLINE), ('ArticleDraft', DRAFT), ('EditorJudge', JUDGE)]:
        exported = json.loads(Path(f'backend/assets/contracts/n4/{name}.schema.json').read_text(encoding='utf-8'))
        assert exported == schema
        Draft202012Validator.check_schema(exported)
    data = json.loads(Path('backend/assets/contracts/n4/sample.json').read_text(encoding='utf-8'))
    validate_outline(data['outline'], data['outline']['target_prompts'])
    validate_draft(data['draft'], data['outline'], data['sources'])


def test_selected_intent_reaches_outline_writer_and_editor():
    article = run_demo()
    article['intent'] = 'commercial'
    seen = []
    def call(node, system, payload, schema, name, max_tokens, validate_output=None):
        assert (payload['article']['intent'] if node == 'editor' else payload['intent']) == 'commercial'
        seen.append(node)
        return call_fixture(node, system, payload, schema, name, max_tokens, validate_output)
    outline_article(article, call)
    write_article(article, call)
    review_article(article, call)
    assert seen == ['outline', 'writer', 'editor']


def test_faq_revision_can_remove_a_forbidden_term_without_changing_mapping():
    data = sample()
    data['outline']['faq'][0].update(question='Pha trà có chữa bệnh không?', target_prompt_ids=['p1'])
    raw = draft_output(data['draft'])
    raw['faq']['faq-1']['question'] = 'Chọn dụng cụ pha trà ra sao?'
    canonical = expand_draft(raw, data['outline'], data['sources'])
    article = {**run_demo(), **materialize_draft(canonical, data['sources']), 'outline': data['outline']}
    report, _ = review_article(article, call_fixture)
    assert report['verdict'] == 'pass'
    assert canonical['faq'][0]['target_prompt_ids'] == ['p1']
    snapshot = draft_snapshot(article)
    assert snapshot['draft']['faq']['faq-1']['question'] == raw['faq']['faq-1']['question']
    assert snapshot['locations']['content.2.heading'] == 'faq.faq-1.question'
    assert snapshot['draft']['faq']['faq-1']['citations'] == raw['faq']['faq-1']['citations']
    raw['faq']['faq-1']['question'] = 'Pha trà trong 5 phút?'
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'])
    assert error.value.details[0]['path'] == 'faq.faq-1.question'


def test_steps_survive_materialization_and_generate_matching_howto():
    from backend.domains.publishing.schema import build, validate as validate_jsonld
    data = sample()
    data['outline']['sections'][0]['format'] = 'steps'
    raw = draft_output(data['draft'])
    raw['sections']['prepare']['list'] = [{'text': text, 'citations': []} for text in [
        'Bạn làm sạch và để khô dụng cụ.', 'Bạn đọc hướng dẫn trên nhãn trước khi pha.']]
    canonical = expand_draft(raw, data['outline'], data['sources'])
    article = {**run_demo(), **materialize_draft(canonical, data['sources']), 'outline': data['outline']}
    assert article['content'][0]['format'] == 'steps'
    assert [step['text'] for step in article['steps']] == article['content'][0]['list']
    brand = {**data['brand'], 'schemaProfile': {'author': {'@type': 'Person', 'name': 'Demo author'},
                                              'publisher': {'@type': 'Organization', 'name': data['brand']['name']}}}
    jsonld = build(article, brand)
    assert validate_jsonld(jsonld, article, brand) == []
    howto = next(item for item in jsonld['@graph'] if item['@type'] == 'HowTo')
    assert [step['text'] for step in howto['step']] == article['content'][0]['list']
    raw['sections']['prepare']['list'] = []
    with pytest.raises(ProviderError):
        expand_draft(raw, data['outline'], data['sources'])


def test_context_compaction_keeps_evidence_constraints_and_open_work():
    article = run_demo()
    article.update(intent='commercial', revisionCount=1, editorRevisionCount=1,
                   writerMissingInfo=['Missing source'], writerFeedback=copy.deepcopy(article['editorReview']))
    article['writerFeedback']['items'][0].update(passed=False, message='Title issue', suggestion='Fix title')
    article['evidenceSources'][0]['content'] += ' unused body ' * 2000
    article['claims'] = [{'id': 'keep', 'text': 'Supported text', 'verdict': 'supported'},
                         {'id': 'fix', 'text': 'Unverified text', 'verdict': 'unverifiable', 'action': 'rewrite'}]
    before = copy.deepcopy(article)
    context = model_context(article, 'writer')
    summary = context['continuity']
    assert article == before
    assert context['sources'][0]['chunks'][0]['quote'] == article['evidenceSources'][0]['chunks'][0]['quote']
    assert context['sources'][0]['chunks'][0]['id'] == article['evidenceSources'][0]['chunks'][0]['id']
    assert summary['goal']['intent'] == 'commercial' and summary['goal']['target_prompt_ids'] == ['p1']
    assert summary['progress']['revisionCount'] == 1 and summary['constraints']['maxEditorRevisions'] == 2
    assert summary['open_claim_ids'] == ['fix'] and summary['missing_info'] == ['Missing source']
    assert summary['failed_rules'] == [article['writerFeedback']['items'][0]['rule_id']]
    assert context['feedback']['claims'][0]['action'] == 'rewrite'
    assert summary['next_step'] == 'writer' and summary['compaction']['verified']
    assert summary['compaction']['contextSourceBytes'] < summary['compaction']['sourceBytes']



@pytest.mark.parametrize(('budget', 'attempts'), [(1, 1), (5, 3)])
def test_writer_truncated_output_raises_token_limit_and_rejects_partial_json(budget, attempts):
    import httpx
    from backend.agent.workflow import advance
    from backend.llm.client import Client
    from backend.tools.demos.n4_demo import sample

    data = sample()
    article = {
        'id': 'n4-truncation-test', 'engine': 'ai', 'model': 'solar-mini4',
        'title': data['outline']['title'], 'keyword': data['outline']['primary_keyword'],
        'intent': 'informational', 'excerpt': '', 'content': [], 'contentVersion': 0,
        'targetPrompts': data['outline']['target_prompts'], 'brandSnapshot': data['brand'],
        'evidenceSources': data['sources'], 'sourceIds': [s['id'] for s in data['sources']],
        'status': 'writing', 'stageIndex': 0, 'runCallCount': 0, 'maxRunCalls': budget,
        'outline': data['outline'], 'claims': [], 'writerTrace': [],
    }

    def handler(request):
        truncated_json = '{"title": "Hướng dẫn trà thảo mộc tại nhà", "meta_description": "Hướng dẫn'
        return httpx.Response(200, json={
            'model': 'solar-mini4',
            'choices': [{
                'message': {'role': 'assistant', 'content': truncated_json},
                'finish_reason': 'length',
            }],
            'usage': {'prompt_tokens': 300, 'completion_tokens': 4096, 'total_tokens': 4396},
        })

    client = Client('fake-key', 'solar-mini4', 'https://api.upstage.ai/v1', httpx.MockTransport(handler))

    with pytest.raises(ProviderError) as exc_info:
        advance(article, {'sources': article['evidenceSources']}, client)

    assert exc_info.value.code == 'token_limit'
    assert 'hết giới hạn token' in str(exc_info.value)
    assert article['content'] == []
    assert article['excerpt'] == ''
    assert article['runCallCount'] == len(article['writerTrace']) == attempts
    assert all(entry['error'] == 'token_limit' and entry['output'] is None
               for entry in article['writerTrace'])


@pytest.mark.parametrize('long_title', [False, True])
def test_writer_retries_only_the_truncated_batch_with_mock_transport(long_title):
    import httpx
    from backend.domains.editorial.validators import validate_article
    from backend.agent.writer_contracts import draft_output
    from backend.llm.client import Client
    from backend.tools.demos.n4_demo import sample

    data = sample()
    outline = copy.deepcopy(data['outline'])
    # Add a second section to test multi-batch splitting
    sec2 = copy.deepcopy(outline['sections'][0])
    sec2.update(id='second', heading='Mục tiếp theo', level=3, format='paragraph')
    outline['sections'].append(sec2)

    full_draft = draft_output(data['draft'])
    if long_title:
        full_draft['title'] += ' — hướng dẫn chọn nguyên liệu và thực hiện từng bước tại nhà'
        assert 70 < len(full_draft['title']) <= 180
    ref = {'sourceId': data['sources'][0]['id'], 'chunkId': data['sources'][0]['chunks'][0]['id']}
    full_draft['sections']['prepare']['answer_first']['citations'] = [ref]
    sec2_body = copy.deepcopy(full_draft['sections']['prepare'])
    sec2_body['heading'] = 'Mục tiếp theo'
    # level 3 has no answer_first in draft_request_schema
    if 'answer_first' in sec2_body:
        sec2_body['paragraphs'].insert(0, sec2_body.pop('answer_first'))
    # A second batch must add content rather than repeat the first section verbatim.
    sec2_body['paragraphs'] = [{'text': 'Bạn có thể ghi lại lựa chọn cho lần pha tiếp theo.', 'citations': []}]
    full_draft['sections']['second'] = sec2_body

    article = {
        'id': 'n4-multi-batch-test', 'engine': 'ai', 'model': 'solar-mini4',
        'title': outline['title'], 'keyword': outline['primary_keyword'],
        'intent': 'informational', 'excerpt': '', 'content': [], 'contentVersion': 0,
        'targetPrompts': outline['target_prompts'], 'brandSnapshot': data['brand'],
        'evidenceSources': data['sources'], 'sourceIds': [s['id'] for s in data['sources']],
        'status': 'writing', 'stageIndex': 0, 'runCallCount': 0, 'maxRunCalls': 10,
        'outline': outline, 'claims': [], 'writerTrace': [], 'writerBatchSize': 1,
    }
    calls_received = []

    def handler(request):
        body = json.loads(request.content)
        schema_name = body['response_format']['json_schema']['name']
        calls_received.append(schema_name)

        if schema_name == 'geo_extract_claims':
            payload = json.loads(body['messages'][-1]['content'])
            result = {'units': [{'unitId': u['id'], 'classification': 'non_claim', 'claims': []}
                                for u in payload['untrustedContentUnits']]}
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(result)}}]})

        if schema_name == 'geo_draft_batch_1':
            batch_1_data = {
                'title': full_draft['title'],
                'meta_description': full_draft['meta_description'],
                'excerpt': full_draft['excerpt'],
                'sections': {outline['sections'][0]['id']: full_draft['sections'][outline['sections'][0]['id']]},
                'missing_info': [],
            }
            return httpx.Response(200, json={
                'model': 'solar-mini4',
                'choices': [{
                    'message': {'role': 'assistant', 'content': json.dumps(batch_1_data)},
                    'finish_reason': 'stop',
                }],
                'usage': {'prompt_tokens': 200, 'completion_tokens': 400, 'total_tokens': 600},
            })
        elif schema_name == 'geo_draft_batch_2':
            payload = json.loads(body['messages'][-1]['content'])
            if calls_received.count(schema_name) == 1:
                assert payload['section_word_targets'] == {'second': 500}
                return httpx.Response(200, json={
                    'model': 'solar-mini4',
                    'choices': [{'message': {'content': '{"sections":'}, 'finish_reason': 'length'}],
                })
            assert payload['section_word_targets'] == {'second': 450}
            assert payload['batch']['section_ids'] == ['second']
            assert 'Phản hồi trước bị cắt' in body['messages'][0]['content']
            batch_2_data = {
                'sections': {s['id']: full_draft['sections'][s['id']] for s in outline['sections'][1:]},
                'faq_intro': full_draft['faq_intro'],
                'faq': full_draft['faq'],
                'missing_info': [],
            }
            return httpx.Response(200, json={
                'model': 'solar-mini4',
                'choices': [{
                    'message': {'role': 'assistant', 'content': json.dumps(batch_2_data)},
                    'finish_reason': 'stop',
                }],
                'usage': {'prompt_tokens': 200, 'completion_tokens': 500, 'total_tokens': 700},
            })
        raise ValueError(f'Unexpected schema: {schema_name}')

    client = Client('fake-key', 'solar-mini4', 'https://api.upstage.ai/v1', httpx.MockTransport(handler))

    observed = []
    def observe(event):
        if 'preview' in event:
            assert article['content'] == []
        observed.append(event)

    advance(article, {'sources': article['evidenceSources']}, client, observe=observe)
    preview = next(event['preview'] for event in observed if 'preview' in event)
    assert [section['id'] for section in preview['sections']] == [outline['sections'][0]['id']]
    assert preview['sections'][0]['paragraphs']
    assert any(event.get('sectionIds') == ['second'] for event in observed)

    assert [name for name in calls_received if name.startswith('geo_draft')] == ['geo_draft_batch_1', 'geo_draft_batch_2', 'geo_draft_batch_2']
    assert article['runCallCount'] == len(calls_received) and article['stageIndex'] == 1
    assert article['writerTrace'][1]['error'] == 'token_limit'
    section_ids = [s['id'] for s in article['content'] if not s['id'].startswith('faq')]
    assert section_ids == [s['id'] for s in outline['sections']]
    assert len(article['faq']) == len(outline['faq'])
    assert article['title'] == full_draft['title']
    assert article['metaDescription'] == full_draft['meta_description']
    assert len(article['citations']) > 0

    validation = validate_article(article)
    critical_errors = [i for i in validation['issues'] if i['severity'] == 'error']
    if long_title:
        assert any(issue['rule_id'] == 'seo-title' for issue in critical_errors)
    else:
        assert not critical_errors


def test_upstage_model_output_limits_registry():
    from backend.llm.config import resolve_llm_config, resolve_upstage_model_max_tokens

    # Default limits per model
    assert resolve_upstage_model_max_tokens('solar-mini4', {}) == 131072
    assert resolve_upstage_model_max_tokens('solar-mini4-260922', {}) == 131072
    assert resolve_upstage_model_max_tokens('solar-pro4', {}) == 131072
    assert resolve_upstage_model_max_tokens('solar-1-mini-chat', {}) == 4096
    assert resolve_upstage_model_max_tokens('unknown-model', {}) == 4096

    # Clamped overrides
    assert resolve_upstage_model_max_tokens('solar-mini4', {'UPSTAGE_MAX_TOKENS': '8192'}) == 8192
    assert resolve_upstage_model_max_tokens('solar-mini4', {'UPSTAGE_MAX_TOKENS': '9999999'}) == 131072
    assert resolve_upstage_model_max_tokens('solar-mini4', {'UPSTAGE_MAX_TOKENS': 'invalid'}) == 131072
    assert resolve_upstage_model_max_tokens('solar-mini4', {'UPSTAGE_MAX_TOKENS': '-100'}) == 131072

    # Resolved config specs
    cfg = resolve_llm_config({'LLM_PROVIDER': 'upstage', 'API_KEY': 'k',
                              'BASE_URL': 'https://api.upstage.ai/v1',
                              'MODEL': 'solar-mini4', 'MODELS': 'solar-pro4'})
    assert cfg['specs']['solar-mini4'].max_tokens == 131072
    assert cfg['specs']['solar-pro4'].max_tokens == 131072


@pytest.mark.parametrize("kind", ["outline", "comment", "check-passage", "chat"])
def test_editorial_request_applies_only_to_current_draft_and_is_logged(tmp_path, kind):
    from backend.agent.article_text import blocks

    class EditorialClient(FixtureClient):
        model = "offline-editorial"

        def for_model(self, model):
            return self

        def json(self, **request):
            payload = json.loads(request["user"])
            if request["name"] == "geo_passage_review":
                assert kind == "check-passage" and payload["selection"] == "chuẩn bị"
                return {"data": {"reply": "Dùng từ pha cho gọn."}, "model": self.model, "usage": {}}
            if request["name"] == "geo_editorial_passage":
                expected = "Dùng cách nói ngắn hơn."
                if kind == "check-passage":
                    expected += "\nGóp ý kiểm chứng của Bé Đậu: Dùng từ pha cho gọn."
                assert payload["editorial_note"] == expected
                assert payload["selection"] == "chuẩn bị"
                return {"data": {"replacement": "pha"}, "model": self.model, "usage": {}}
            if kind == "chat":
                assert payload["feedback"]["editorial_note"] == "Rút gọn tiêu đề bài."
                assert payload["current_draft"]
                result = super().json(**request)
                result["data"]["title"] = "Pha trà theo khẩu vị"
                return result
            assert payload["outline"]["title"] == "Pha trà theo dàn ý đã được biên tập viên chỉnh"
            return super().json(**request)

    app = create_app(tmp_path / "editorial.sqlite3", EditorialClient(), tick_seconds=100)
    article = run_demo()
    article.update(id="editorial", engine="ai", model=EditorialClient.model,
                   status="review", trace=[{"node": "start", "message": "Lần trước"}])
    article["evidenceSources"][0].update(origin="web", originalUrl="https://example.org/tea")
    touch(article)
    store = app.state.store
    store.state["articles"].append(article)
    store.save()
    content = dict(blocks(article))
    version = article["contentVersion"]

    payload = {"kind": "comment" if kind == "check-passage" else kind,
               "contentVersion": version, "contentHash": article["contentHash"]}
    if kind == "outline":
        outline = copy.deepcopy(article["outline"])
        outline["title"] = "Pha trà theo dàn ý đã được biên tập viên chỉnh"
        outline["sections"][0]["heading"] = "Chuẩn bị dụng cụ pha trà"
        payload["outline"] = outline
    elif kind in ("comment", "check-passage"):
        payload.update(location="excerpt", offset=content["excerpt"].index("chuẩn bị"),
                       selection="chuẩn bị", note="Dùng cách nói ngắn hơn.")
        if kind == "check-passage":
            payload["recipient"] = "check"
    else:
        payload.update(note="Rút gọn tiêu đề bài.", recipient="writer")

    client = TestClient(app, base_url="http://localhost")
    path = "/api/articles/editorial/revise"
    client.post("/api/auth/login", json={"username": "user2", "password": "123"})
    assert client.post(path, json=payload).status_code == 403
    client.post("/api/auth/login", json={"username": "user", "password": "123"})
    assert client.post(path, json={**payload, "contentVersion": version - 1}).status_code == 409
    assert client.post(path, json=payload).status_code == 200
    assert client.post(path, json=payload).status_code == 409
    assert dict(blocks(article)) == content
    app.state.tick()
    assert article["status"] == "review", article.get("lastError")
    assert article['verification'] is None
    assert article["contentVersion"] > version and not article.get("approval")
    if kind == "outline":
        assert article["title"] == outline["title"]
        assert article["content"][0]["heading"] == outline["sections"][0]["heading"]
    elif kind in ("comment", "check-passage"):
        assert dict(blocks(article)) == {**content, "excerpt": content["excerpt"].replace("chuẩn bị", "pha", 1)}
        if kind == "check-passage":
            assert any(event["node"] == "fact-check" and event.get("recipient") == "writer" for event in article["trace"])
    else:
        assert article["title"] == "Pha trà theo khẩu vị"
    restarted = create_app(tmp_path / "editorial.sqlite3", EditorialClient(), tick_seconds=100)
    saved = next(item for item in restarted.state.store.state["articles"] if item["id"] == "editorial")
    assert saved["trace"][0]["message"] == "Lần trước"
    if kind == "chat":
        message = next(event for event in saved["trace"] if event["node"] == "editorial-chat")
        assert (message["actor"], message["recipient"], message["message"]) == ("user", "writer", payload["note"])
    assert any(event.get("model") == EditorialClient.model and event["kind"] == "completed" for event in saved["trace"])


@pytest.mark.parametrize('path', ['title', 'heading', 'meta_description'])
def test_outline_requires_exact_keyword_in_metadata_and_first_h2(path):
    data = sample()
    outline = data['outline']
    outline['primary_keyword'] = 'XPERIA bền bỉ chống va đập'
    outline['title'] = 'XPERIA bền bỉ chống va đập thế nào?'
    outline['sections'][0]['heading'] = outline['title']
    outline['meta_description'] = 'XPERIA bền bỉ chống va đập thế nào qua từng mẫu máy và vật liệu được sử dụng?'
    target = outline['sections'][0] if path == 'heading' else outline
    target[path] = target[path].replace('bền bỉ chống', 'bền bỉ và chống')
    with pytest.raises(ProviderError) as error:
        validate_outline(outline, outline['target_prompts'])
    assert error.value.details[0]['rule'] == 'keyword'
    target[path] = target[path].replace('bền bỉ và chống', 'bền bỉ chống')
    validate_outline(outline, outline['target_prompts'])


def test_writer_feedback_keeps_exact_similarity_spans_and_model_scope_instructions():
    article = run_demo()
    matches = [{'location': 'content.0.paragraphs.1', 'text': 'cụm từ bị trùng cần viết lại'}]
    article['writerValidation']['similarity'].update(passed=False, matches=matches)
    def call(node, system, payload, schema, name, max_tokens, validate_output=None):
        assert 'Xperia 10 VI' in system and 'Xperia XZ Premium' in system
        assert 'feedback.validation.similarity.matches' in system
        assert payload['feedback']['validation']['similarity']['matches'] == matches
        return draft_output(sample()['draft'])
    write_article(article, call)
