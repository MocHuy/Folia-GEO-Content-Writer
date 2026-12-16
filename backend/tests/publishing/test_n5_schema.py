"""UC-06 offline acceptance cases. Deterministic fixtures, zero provider calls."""
import copy
import json

import pytest

from backend.domains.publishing.schema import build, generate, generate_with_client, script, structure_errors, validate


@pytest.fixture
def sample():
    article = {'id': 'sample', 'title': 'Cách pha trà "dịu"', 'excerpt': 'Hướng dẫn mẫu.',
               'contentHash': 'hash', 'createdAt': '2026-11-01T00:00:00Z',
               'contentModifiedAt': '2026-11-02T00:00:00Z', 'content': [
                   {'heading': 'Chuẩn bị', 'paragraphs': ['Rửa bình.']},
                   {'heading': 'Pha trà', 'paragraphs': ['Thêm trà và nước.']},
                   {'heading': 'Dùng bình "nào"?', 'paragraphs': ['Bình sạch, không chứa </script><script>alert(1)</script>.']}]}
    brand = {'name': 'Thương hiệu mẫu', 'schemaProfile': {
        'author': {'@type': 'Person', 'name': 'Tác giả được cấu hình'},
        'publisher': {'@type': 'Organization', 'name': 'Thương hiệu mẫu'}}}
    return article, brand


def test_faq_verbatim_and_special_characters(sample):
    article, brand = sample
    article['faq'] = [{'question': article['content'][2]['heading'], 'answer': article['content'][2]['paragraphs'][0]}]
    result = generate(article, brand, 'revision-1')
    assert result['valid'] and not result['errors']
    question = result['jsonld']['@graph'][2]['mainEntity'][0]
    assert question['acceptedAnswer']['text'] == article['faq'][0]['answer']
    encoded = script(result['jsonld'])
    assert encoded.count('</script>') == 1
    assert json.loads(encoded.removeprefix('<script type="application/ld+json">').removesuffix('</script>')) == result['jsonld']


def test_howto_only_real_steps_in_order(sample):
    article, brand = sample
    article['steps'] = [{'name': s['heading'], 'text': s['paragraphs'][0]} for s in article['content'][:2]]
    result = build(article, brand)
    assert result['@graph'][2]['@type'] == 'HowTo'
    assert [s['position'] for s in result['@graph'][2]['step']] == [1, 2]
    article['steps'].reverse()
    assert not generate(article, brand, 'r')['valid']


def test_no_faq_no_steps_omits_types(sample):
    article, brand = sample
    assert [v['@type'] for v in build(article, brand)['@graph']] == ['Article', 'Organization']


@pytest.mark.parametrize('field', ['aggregateRating', 'review', 'datePublished', 'unknown'])
def test_reject_invented_rating_review_and_fields(sample, field):
    article, brand = sample
    document = build(article, brand)
    document['@graph'][0][field] = {'ratingValue': 5}
    assert validate(document, article, brand)


def test_fabricated_faq_and_wrong_author_are_rejected(sample):
    article, brand = sample
    article['faq'] = [{'question': 'Câu hỏi không có trong bài?', 'answer': 'Câu trả lời bịa.'}]
    assert not generate(article, brand, 'r')['valid']
    article.pop('faq')
    document = build(article, brand)
    document['@graph'][0]['author']['name'] = 'Người khác'
    assert validate(document, article, brand)


def test_faq_pair_must_belong_to_the_same_section(sample):
    article, brand = sample
    first, second, third = article['content']
    article['faq'] = [{'question': third['heading'], 'answer': third['paragraphs'][0]}]
    assert structure_errors(article) == []
    # The answer may be a later paragraph of the same section, as the editor's legacy FAQ rule allows.
    third['paragraphs'].append('Rửa lại bình sau khi dùng.')
    article['faq'] = [{'question': third['heading'], 'answer': third['paragraphs'][1]}]
    assert structure_errors(article) == []
    assert generate(article, brand, 'r')['valid']

    pairs = {
        'answer of another section': (first['heading'], second['paragraphs'][0]),
        'question of one section, answer of the last': (second['heading'], third['paragraphs'][0]),
        'answer is a heading, not a paragraph': (first['heading'], second['heading']),
    }
    for name, (question, answer) in pairs.items():
        article['faq'] = [{'question': question, 'answer': answer}]
        errors = structure_errors(article)
        assert [error.split(':', 1)[0] for error in errors] == ['faq[0]'], name
        result = generate(article, brand, 'r')
        assert not result['valid'] and result['jsonld'] is None, name
        assert result['attempts'][0]['errors'] == errors, name
        assert all(question not in error and answer not in error for error in errors), name

    # A valid pair next to a crossed pair: only the crossed one is reported, with its own index.
    article['faq'] = [{'question': third['heading'], 'answer': third['paragraphs'][0]},
                      {'question': first['heading'], 'answer': second['paragraphs'][0]}]
    assert [error.split(':', 1)[0] for error in structure_errors(article)] == ['faq[1]']


def test_validate_reports_source_paths_for_dates_entities_faq_and_steps(sample):
    article, brand = sample
    article['faq'] = [{'question': article['content'][2]['heading'], 'answer': article['content'][2]['paragraphs'][0]}]
    article['steps'] = [{'name': s['heading'], 'text': s['paragraphs'][0]} for s in article['content'][:2]]
    document = build(article, brand)
    graph = document['@graph']
    graph[0]['dateModified'] = '2026-11-02T00:00:00+00:00'  # same instant, wrong source string
    graph[0]['author'] = {'@type': 'Person', 'name': 'Giá trị không tin cậy', 'url': 'https://example.com/'}
    graph[2]['mainEntity'][0]['acceptedAnswer']['text'] = 'Giá trị không tin cậy'
    graph[3]['step'][0]['position'] = 2
    graph[3]['step'].pop()

    errors = validate(document, article, brand)
    assert {error.split(':', 1)[0] for error in errors} == {
        '/@graph/0/dateModified', '/@graph/0/author', '/@graph/0/author/name',
        '/@graph/2/mainEntity/0/acceptedAnswer/text', '/@graph/3/step', '/@graph/3/step/0/position',
    }
    assert 'Cần đúng 2 mục.' in ' '.join(errors)
    assert all('Giá trị không tin cậy' not in error for error in errors)
    assert not validate(build(article, brand), article, brand)


def test_validate_reports_missing_fields_without_echoing_unknown_keys(sample):
    article, brand = sample
    document = build(article, brand)
    del document['@graph'][1]['name']
    document['@graph'][1]['model-controlled/instruction'] = 'Nội dung không tin cậy'

    errors = validate(document, article, brand)
    assert any(error.startswith('/@graph/1/name: Thiếu') for error in errors)
    assert any(error.startswith('/@graph/1: Có trường ngoài') for error in errors)
    assert all('model-controlled' not in error and 'Nội dung không tin cậy' not in error for error in errors)


def test_missing_profile_dates_and_modified_date(sample):
    article, brand = sample
    before = build(article, brand)
    article['contentModifiedAt'] = '2026-11-03T12:00:00+07:00'
    assert build(article, brand)['@graph'][0]['dateModified'] != before['@graph'][0]['dateModified']
    article['contentModifiedAt'] = 'not-a-date'
    assert not generate(article, brand, 'r')['valid']
    article['contentModifiedAt'] = '2026-11-03T12:00:00'  # timezone required
    assert not generate(article, brand, 'r')['valid']
    article.pop('createdAt')
    assert not generate(article, brand, 'r')['valid']
    assert not generate(sample[0], {'name': brand['name']}, 'r')['valid']


def test_date_modified_follows_the_refresh_flow_of_a_published_article(sample):
    from backend.domains.authoring import apply_refresh_proposal, build_refresh_proposal
    _, brand = sample
    article = {'id': 'refresh', 'status': 'published', 'contentVersion': 1, 'title': 'Cách pha trà',
               'excerpt': 'BAN tea', 'createdAt': '2020-01-01T00:00:00Z', 'content': [
                   {'heading': 'Pha trà', 'paragraphs': ['Thêm trà và nước.']}]}
    # Never edited: dateModified falls back to createdAt, not to the current clock.
    before = build(article, brand)['@graph'][0]
    assert before['dateModified'] == before['dateCreated'] == '2020-01-01T00:00:00Z'

    proposal = build_refresh_proposal(article, [{'id': 'source'}], {'forbidden': 'BAN'})
    apply_refresh_proposal(article, proposal)
    assert article['excerpt'] == 'tea' and article['contentModifiedAt'] > article['createdAt']
    result = generate(article, brand, 'r')
    graph = result['jsonld']['@graph'][0]
    assert result['valid'], result['errors']
    assert graph['dateModified'] == article['contentModifiedAt'] != before['dateModified']
    assert graph['dateCreated'] == '2020-01-01T00:00:00Z'
    # A document still carrying the old dateModified is rejected against the refreshed article.
    stale = copy.deepcopy(result['jsonld'])
    stale['@graph'][0]['dateModified'] = before['dateModified']
    assert any(error.startswith('/@graph/0/dateModified') for error in validate(stale, article, brand))


def test_date_modified_follows_an_api_edit_of_the_draft(tmp_path):
    from fastapi.testclient import TestClient

    from backend.app import create_app
    app = create_app(tmp_path / 'workspace.json', tick_seconds=100)
    article = next(item for item in app.state.store.state['articles'] if item['id'] == 'a1')
    brand = {'name': 'Thương hiệu mẫu', 'schemaProfile': {
        'author': {'@type': 'Person', 'name': 'Tác giả được cấu hình'},
        'publisher': {'@type': 'Organization', 'name': 'Thương hiệu mẫu'}}}
    article.update(engine='ai', createdAt='2020-01-01T00:00:00Z')
    article.pop('contentModifiedAt', None)
    for key in ('faq', 'steps'):
        article.pop(key, None)
    assert build(article, brand)['@graph'][0]['dateModified'] == '2020-01-01T00:00:00Z'

    sections = copy.deepcopy(article['content'])
    sections[0]['paragraphs'][0] += ' Bản sửa.'
    with TestClient(app, base_url='http://localhost') as client:
        assert client.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
        response = client.post('/api/articles/a1/edit', json={'content': sections})
    assert response.status_code == 200, response.text
    modified = response.json()['contentModifiedAt']
    assert modified > '2020-01-01T00:00:00Z'
    result = generate(article, brand, 'r')
    assert result['valid'], result['errors']
    assert result['jsonld']['@graph'][0]['dateModified'] == modified
    assert result['jsonld']['@graph'][0]['dateCreated'] == '2020-01-01T00:00:00Z'


def test_repair_stops_at_two_and_validates_every_output(sample):
    article, brand = sample
    calls = []
    def broken(candidate, errors):
        calls.append(errors)
        return {'aggregateRating': 5}
    result = generate(article, brand, 'r', candidate='{bad json', repair=broken)
    assert not result['valid'] and len(calls) == 2 and len(result['attempts']) == 3
    calls.clear()
    def good(candidate, errors):
        calls.append(errors)
        return build(article, brand)
    result = generate(article, brand, 'r', candidate={}, repair=good)
    assert result['valid'] and len(calls) == 1


def test_default_repairs_from_source_without_inventing_values(sample):
    article, brand = sample
    result = generate(article, brand, 'r', candidate={'aggregateRating': 5})
    assert result['valid'] and len(result['attempts']) == 2
    assert 'aggregateRating' not in json.dumps(result['jsonld'])


def test_model_contract_bounded_repairs_and_no_silent_fallback(sample):
    from backend.contracts.llm_contracts import ProviderError
    article, brand = sample
    class Stub:
        provider = 'offline-stub'
        calls = 0
        def json(self, **kwargs):
            self.calls += 1
            assert kwargs['name'] == 'folio_jsonld'
            payload = json.loads(kwargs['user'])
            previous = payload['previousErrors']
            assert 'content' not in payload['article']
            assert payload['brand'] == {'schemaProfile': brand['schemaProfile']}
            if self.calls == 1:
                assert previous == []
            else:
                assert previous == ['/@graph/0/headline: Giá trị phải khớp nguyên văn nguồn.']
            value = build(article, brand)
            if self.calls < 3:
                value['@graph'][0]['headline'] = 'Tiêu đề bịa'
            return {'data': value, 'usage': {'totalTokens': 1}}
    client = Stub()
    result = generate_with_client(article, brand, 'r', client)
    assert result['valid'] and result['providerCalls'] == client.calls == 3
    assert result['method'] == 'llm-schema-subset-v1'
    class Broken:
        def json(self, **kwargs):
            raise ProviderError('connection', 'Provider unavailable')
    with pytest.raises(ProviderError):
        generate_with_client(article, brand, 'r', Broken())


def test_model_contract_retries_schema_validation_without_falling_back(sample):
    from backend.contracts.llm_contracts import validate as validate_wire
    article, brand = sample
    expected = '/@graph/0: Không đúng cấu trúc JSON-LD (oneOf).'

    class Stub:
        calls = 0

        def json(self, **kwargs):
            previous = json.loads(kwargs['user'])['previousErrors']
            assert previous == ([expected] if self.calls else [])
            self.calls += 1
            document = build(article, brand)
            document['@graph'][0]['review'] = 'Không được lặp lại đoạn này.'
            return {'data': validate_wire(kwargs['schema'], document)}

    client = Stub()
    result = generate_with_client(article, brand, 'r', client)
    assert not result['valid'] and result['jsonld'] == {}
    assert result['providerCalls'] == client.calls == 3
    assert result['errors'] == [expected]
    assert all(attempt['errors'] == [expected] for attempt in result['attempts'])
