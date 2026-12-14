"""UC-06 offline acceptance cases. Deterministic fixtures, zero provider calls."""
import copy
import json

import pytest

from backend.domains.publishing.schema import build, generate, generate_with_client, script, validate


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
