import copy
import json

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend.agent.content import begin, content_hash, touch
from backend.agent.editor import JUDGE, RUBRIC, judge_schema, judgment_items, review_article, validate_judgment
from backend.agent.retrieval import POLICY
from backend.agent.workflow import advance
from backend.agent.writer import draft_snapshot, materialize_draft, model_context, outline_article, write_article
from backend.agent.writer_contracts import DRAFT, OUTLINE, draft_output, draft_request_schema, draft_schema, expand_draft, validate_draft, validate_outline
from backend.app import create_app
from backend.n4_demo import FixtureClient, run_demo, sample
from backend.n5_contracts import editor_gate_errors
from backend.n5_repository import revision_data
from backend.provider import ProviderError, validate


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
    assert result['sections'][0]['paragraphs'] == [response['sections']['prepare']['answer_first']] + response['sections']['prepare']['paragraphs']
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
    from backend.agent.validators import validate_article
    assert 'geo-number-citation' in {i['rule_id'] for i in validate_article(article)['issues']}


def test_answer_first_word_limit_is_enforced_before_materialization():
    data = sample()
    raw = draft_output(data['draft'])
    raw['sections']['prepare']['answer_first']['text'] = 'trà ' * 61
    with pytest.raises(ProviderError) as error:
        expand_draft(raw, data['outline'], data['sources'])
    assert error.value.details[0]['rule'] == 'word_count'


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
    from backend.agent.validators import validate_article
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


@pytest.mark.parametrize('failure', ['shape', 'mapping'])
def test_outline_repairs_at_most_twice_and_records_trace(failure):
    data = sample()
    article = run_demo()
    article.update(stageIndex=-1, runCallCount=0, maxRunCalls=4, sourceIds=[], researchMode='library')
    source = copy.deepcopy(data['sources'][0])
    source.update(origin='web', originalUrl='https://example.org/tea')
    class Client(FixtureClient):
        calls = 0
        def for_model(self, model): return self
        def json(self, **request):
            self.calls += 1
            result = super().json(**request)
            if self.calls <= 2:
                if failure == 'shape':
                    result['data'].pop('meta_description')
                else:
                    result['data']['sections'][0]['target_prompt_ids'] = []
            return result
    client = Client()
    advance(article, {'sources': [source]}, client)
    assert article['stageIndex'] == 0 and client.calls == 3
    assert article['writerTrace'][-1]['attempt'] == 3


def test_writer_api_validation_is_offline_and_editor_keeps_fact_check(tmp_path):
    app = create_app(tmp_path / 'n4.sqlite3', FixtureClient(), tick_seconds=100)
    article = run_demo()
    article.update(id='n4-api', engine='ai', status='review', model='solar-mini4')
    retained = copy.deepcopy(begin(article))
    store = app.state.store
    store.state['articles'].append(article)
    store.save()
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'writer', 'password': '123'})
    assert client.post('/api/articles/n4-api/validate').status_code == 200
    assert client.post('/api/articles/n4-api/editor').status_code == 200
    assert article['verification'] == retained and article['stageIndex'] == 2
    client.post('/api/auth/login', json={'username': 'reviewer', 'password': '123'})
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


def test_editor_writer_loop_stops_after_two_revisions():
    article = run_demo()
    article.update(stageIndex=2, runCallCount=0, maxRunCalls=100, editorRevisionCount=0, revisionCount=0)
    class Client(FixtureClient):
        def for_model(self, model): return self
        def json(self, **request):
            result = super().json(**request)
            if request['name'] == 'geo_editor':
                result['data']['reviews']['geo-direct-answer'].update(passed=False, message='Trả lời chưa trực tiếp.', suggestion='Đưa câu trả lời lên đầu.')
            return result
    for round_number in range(3):
        advance(article, {'sources': article['evidenceSources']}, Client())
        assert article['writerHistory'][-1]['editorReview']['verdict'] == 'revise'
        if round_number < 2:
            assert article['stageIndex'] == 0 and article['writerFeedback']['items']
            article['stageIndex'] = 2
    assert article['editorRevisionCount'] == 2 and article['status'] == 'review'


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
    client.post('/api/auth/login', json={'username': 'writer', 'password': '123'})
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
        exported = json.loads(Path(f'contracts/n4/{name}.schema.json').read_text(encoding='utf-8'))
        assert exported == schema
        Draft202012Validator.check_schema(exported)
    data = json.loads(Path('contracts/n4/sample.json').read_text(encoding='utf-8'))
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
    from backend.n5_schema import build, validate as validate_jsonld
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



def test_writer_truncated_output_raises_token_limit_and_rejects_partial_json():
    import httpx
    from backend.agent.workflow import advance
    from backend.llm.client import Client
    from backend.n4_demo import sample

    data = sample()
    article = {
        'id': 'n4-truncation-test', 'engine': 'ai', 'model': 'solar-mini4',
        'title': data['outline']['title'], 'keyword': data['outline']['primary_keyword'],
        'intent': 'informational', 'excerpt': '', 'content': [], 'contentVersion': 0,
        'targetPrompts': data['outline']['target_prompts'], 'brandSnapshot': data['brand'],
        'evidenceSources': data['sources'], 'sourceIds': [s['id'] for s in data['sources']],
        'status': 'writing', 'stageIndex': 0, 'runCallCount': 0, 'maxRunCalls': 5,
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
    assert len(article['writerTrace']) == 1
    assert article['writerTrace'][0]['error'] == 'token_limit'
    assert article['writerTrace'][0]['output'] is None


def test_writer_multi_batch_completion_with_mock_transport():
    import httpx
    from backend.agent.validators import validate_article
    from backend.agent.writer import write_article
    from backend.agent.writer_contracts import draft_output
    from backend.llm.client import Client
    from backend.n4_demo import sample

    data = sample()
    outline = copy.deepcopy(data['outline'])
    # Add a second section to test multi-batch splitting
    sec2 = copy.deepcopy(outline['sections'][0])
    sec2.update(id='second', heading='Mục tiếp theo', level=3, format='paragraph')
    outline['sections'].append(sec2)

    full_draft = draft_output(data['draft'])
    ref = {'sourceId': data['sources'][0]['id'], 'chunkId': data['sources'][0]['chunks'][0]['id']}
    full_draft['sections']['prepare']['answer_first']['citations'] = [ref]
    sec2_body = copy.deepcopy(full_draft['sections']['prepare'])
    sec2_body['heading'] = 'Mục tiếp theo'
    # level 3 has no answer_first in draft_request_schema
    if 'answer_first' in sec2_body:
        sec2_body['paragraphs'].insert(0, sec2_body.pop('answer_first'))
    full_draft['sections']['second'] = sec2_body

    article = {
        'id': 'n4-multi-batch-test', 'engine': 'ai', 'model': 'solar-mini4',
        'title': outline['title'], 'keyword': outline['primary_keyword'],
        'intent': 'informational', 'excerpt': '', 'content': [], 'contentVersion': 0,
        'targetPrompts': outline['target_prompts'], 'brandSnapshot': data['brand'],
        'evidenceSources': data['sources'], 'sourceIds': [s['id'] for s in data['sources']],
        'status': 'writing', 'stageIndex': 0, 'runCallCount': 0, 'maxRunCalls': 10,
        'outline': outline, 'claims': [], 'writerTrace': [],
    }
    calls_received = []

    def handler(request):
        body = json.loads(request.content)
        schema_name = body['response_format']['json_schema']['name']
        calls_received.append(schema_name)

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

    def call_wrapper(node, system, payload, schema, name, max_tokens, validate_output=None):
        article['runCallCount'] += 1
        res = client.json(system, json.dumps(payload), schema, name, maxTokens=max_tokens)
        validated = validate(schema, res['data'])
        if validate_output:
            validate_output(validated)
        return validated

    write_article(article, call_wrapper, batch_size=1)

    assert calls_received == ['geo_draft_batch_1', 'geo_draft_batch_2']
    assert article['runCallCount'] == 2
    section_ids = [s['id'] for s in article['content'] if not s['id'].startswith('faq')]
    assert section_ids == [s['id'] for s in outline['sections']]
    assert len(article['faq']) == len(outline['faq'])
    assert article['title'] == outline['title']
    assert article['metaDescription'] == full_draft['meta_description']
    assert len(article['citations']) > 0

    validation = validate_article(article)
    critical_errors = [i for i in validation['issues'] if i['severity'] == 'error']
    assert len(critical_errors) == 0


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
