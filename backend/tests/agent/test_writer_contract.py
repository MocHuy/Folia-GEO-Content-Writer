"""Offline regressions for grounded writer output and safe failure diagnostics."""
import copy
import json
import threading
from types import SimpleNamespace

import httpx
import pytest

from backend.agent.schemas import SCHEMAS
from backend.agent.writing import materialize, writer_schema
from backend.api.views import article_view
from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError, validate
from backend.core.runtime import tick
from backend.core.fixtures import TEMPLATE, start


def draft(source_id):
    return {
        'excerpt': 'Bản thảo kiểm thử.',
        'sections': [
            {'heading': f'Mục {index}', 'paragraphs': [{'text': 'Đoạn nội dung.', 'sourceIds': [source_id]}],
             'sourceIds': [source_id], 'table': [], 'list': []}
            for index in range(3)
        ],
    }


@pytest.mark.parametrize('location', ['section', 'paragraph'])
def test_writer_references_are_constrained_to_evidence(location):
    original = copy.deepcopy(SCHEMAS['draft'])
    schema = writer_schema([{'id': 'guide-a'}, {'id': 'guide-b'}])
    data = draft('guide-a')
    validate(schema, data)
    target = data['sections'][0] if location == 'section' else data['sections'][0]['paragraphs'][0]
    target['sourceIds'] = ['invented-secret-reference']
    with pytest.raises(ProviderError) as error:
        validate(schema, data)
    assert error.value.code == 'invalid_output'
    assert 'invented-secret-reference' not in str(error.value)
    assert SCHEMAS['draft'] == original


def test_writer_keeps_empty_references_without_inventing_evidence():
    data = draft('guide-a')
    data['sections'][0]['paragraphs'][0]['sourceIds'] = []
    validate(writer_schema([{'id': 'guide-a'}]), data)
    content = materialize(data, [{'id': 'guide-a'}])['content']
    assert content[0]['paragraphs'] == ['Đoạn nội dung.']
    assert content[1]['paragraphs'] == ['Đoạn nội dung. [1]']
    with pytest.raises(ProviderError, match='mã nguồn'):
        materialize(draft('invented'), [{'id': 'guide-a'}])


def test_writer_without_evidence_cannot_construct_a_request():
    with pytest.raises(ProviderError) as error:
        writer_schema([])
    assert error.value.code == 'missing_sources'


def test_provider_transmits_the_run_specific_source_enum():
    def handler(request):
        body = json.loads(request.content)
        props = body['response_format']['json_schema']['schema']['properties']['sections']['items']['properties']
        assert props['sourceIds']['items']['enum'] == ['guide-a']
        assert props['paragraphs']['items']['properties']['sourceIds']['items']['enum'] == ['guide-a']
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(draft('guide-a'))}, 'finish_reason': 'stop'}]})
    client = Client('stub-only', transport=httpx.MockTransport(handler))
    result = client.json(system='', user='', schema=writer_schema([{'id': 'guide-a'}]), name='geo_draft')
    assert materialize(result['data'], [{'id': 'guide-a'}])['content'][0]['paragraphs'][0].endswith('[1]')


@pytest.mark.parametrize('case,code,status', [
    ('length', 'token_limit', 200), ('json', 'invalid_json', 200),
    ('shape', 'invalid_response', 200), ('auth', 'provider_http', 401),
    ('timeout', 'timeout_read', None),
])
def test_provider_failure_keeps_its_reason_without_leaking_content(case, code, status):
    def handler(request):
        if case == 'timeout':
            raise httpx.ReadTimeout('secret transport content', request=request)
        if case == 'auth':
            return httpx.Response(401, json={'error': {'message': 'secret upstream content'}})
        if case == 'shape':
            return httpx.Response(200, json={'choices': []})
        return httpx.Response(200, json={'choices': [{'message': {'content': 'secret upstream content'}, 'finish_reason': 'length' if case == 'length' else 'stop'}]})
    with pytest.raises(ProviderError) as error:
        Client('secret-key', transport=httpx.MockTransport(handler)).json(system='', user='', schema={'type': 'object'}, name='test')
    assert error.value.code == code
    assert error.value.http_status == status
    assert 'secret' not in str(error.value)


@pytest.mark.parametrize('known', [True, False])
def test_runtime_records_stage_and_only_safe_error_messages(known):
    article = copy.deepcopy(TEMPLATE['articles'][0])
    article.update(engine='ai', status='writing', stageIndex=0, model='solar-mini4',
                   runCallCount=0, outline={}, brandSnapshot=copy.deepcopy(TEMPLATE['brand']))
    from backend.tools.demos.n4_demo import sample
    data = sample()
    article.update(outline=data['outline'], targetPrompts=data['outline']['target_prompts'], evidenceSources=data['sources'])
    store = SimpleNamespace(state={'articles': [article], 'sources': []}, lock=threading.RLock(), save=lambda: None)
    class FailingClient:
        model = 'solar-mini4'
        def for_model(self, model): return self
        def json(self, **kwargs):
            if known:
                raise ProviderError('unknown_sources', 'AI gắn mã nguồn không nằm trong tài liệu được cung cấp.')
            raise ValueError('secret upstream content')
    failures = []
    tick(store, FailingClient(), on_failure=failures.append)
    assert article['status'] == 'failed'
    assert article['lastError'].startswith('Viết bài:')
    assert article['lastFailure']['stage'] == 'writer'
    assert article['lastFailure']['code'] == ('unknown_sources' if known else 'internal_error')
    assert failures == [article['lastFailure']]
    assert 'secret' not in json.dumps(article['trace'][-1])
    assert 'secret' not in article['lastError']
    start(article, TEMPLATE['brand'])
    assert article['lastFailure'] is None and article['lastError'] is None


@pytest.mark.parametrize('exception,code,detail', [
    (httpx.ReadTimeout, 'timeout_read', 'Hết thời gian chờ phản hồi từ dịch vụ AI.'),
    (httpx.ConnectTimeout, 'timeout_connect', 'Hết thời gian chờ thiết lập kết nối tới dịch vụ AI.'),
    (httpx.WriteTimeout, 'timeout_write', 'Hết thời gian gửi yêu cầu tới dịch vụ AI.'),
    (httpx.PoolTimeout, 'timeout_pool', 'Hết thời gian chờ kết nối khả dụng để gửi yêu cầu tới dịch vụ AI.'),
    (httpx.TimeoutException, 'timeout', 'Yêu cầu tới dịch vụ AI hết thời gian chờ, chưa rõ ở khâu nào.'),
    (httpx.ConnectError, 'connection', 'Kết nối tới dịch vụ AI bị lỗi. Kiểm tra mạng và địa chỉ dịch vụ.'),
])
def test_writer_transport_failures_show_distinct_messages(exception, code, detail):
    from backend.tools.demos.n4_demo import sample

    data = sample()
    article = copy.deepcopy(TEMPLATE['articles'][0])
    article.update(engine='ai', status='writing', stageIndex=0, model='solar-mini4',
                   runCallCount=0, outline=data['outline'], brandSnapshot=copy.deepcopy(TEMPLATE['brand']),
                   targetPrompts=data['outline']['target_prompts'], evidenceSources=data['sources'])
    store = SimpleNamespace(state={'articles': [article], 'sources': []}, lock=threading.RLock(), save=lambda: None)

    def fail(request):
        raise exception('secret transport content', request=request)

    tick(store, Client('stub-key', transport=httpx.MockTransport(fail)))
    expected = f'Viết bài: {detail}'
    assert article['status'] == 'failed'
    assert article['lastFailure'] == {'stage': 'writer', 'code': code, 'httpStatus': None}
    assert article['lastError'] == expected
    assert article['trace'][-1]['message'] == expected

    # Previously stored messages get the same diagnostic without changing history.
    old_message = 'Viết bài: Dịch vụ AI phản hồi chậm hoặc chưa kết nối được. Hãy thử lại.'
    article['lastError'] = old_message
    assert article_view(article)['lastError'] == expected
    assert article['lastError'] == old_message


def test_article_view_preserves_failure_message_without_transport_code():
    article = copy.deepcopy(TEMPLATE['articles'][0])
    article.update(status='failed', lastError='Viết bài: Bản thảo thiếu nguồn.')
    assert article_view(article)['lastError'] == article['lastError']
    article['lastFailure'] = {'stage': 'writer', 'code': 'missing_sources'}
    assert article_view(article)['lastError'] == article['lastError']
