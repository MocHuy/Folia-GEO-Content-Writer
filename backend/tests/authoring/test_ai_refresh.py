import copy
import json

import pytest
from fastapi.testclient import TestClient

from backend.agent.article_text import blocks
from backend.domains.authoring.ai_refresh import generate_refresh
from backend.domains.authoring import apply_refresh_proposal, RefreshDomainError
from backend.contracts.llm_contracts import ProviderError
from backend.tests.authoring.test_authoring_refresh import _login, _published_fixture
from backend.tests.newsroom.test_newsrooms import room_payload


def edits(text, reason='Update', citations=(), sentence=1):
    return {'edits': [dict(sentence=sentence, text=text, reason=reason, citations=list(citations))]}


class RefreshStub:
    model = 'offline-refresh-stub'

    def __init__(self, fail=False, observe=None):
        self.fail = fail
        self.observe = observe
        self.calls = 0

    def json(self, **request):
        self.calls += 1
        payload = json.loads(request['user'])
        if self.observe:
            self.observe(payload)
        if self.fail:
            return {'data': {'unexpected': 'invalid'}}
        return {'data': {path: edits('Nội dung được cập nhật theo tài liệu đã lưu.',
                                     'Diễn đạt lại theo yêu cầu cập nhật.')
                         for path in payload['selected']}}


@pytest.mark.parametrize('scope', ['all', 'selected'])
def test_ai_generates_scoped_diff_then_owner_accepts(tmp_path, scope):
    app = _published_fixture(tmp_path)
    stub = RefreshStub()
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        room = client.post('/api/newsrooms', json=room_payload('Refresh solo')).json()
        tenant = app.state.newsroom_services.get(room['id'], room['name'])
        tenant.store.state['articles'] = copy.deepcopy(app.state.store.state['articles'])
        tenant.store.state['sources'] = copy.deepcopy(app.state.store.state['sources'])
        tenant.store.save()
        tenant.api_handlers.articles.ai_client = stub
        headers = {'X-Folio-Newsroom': room['id']}
        url = '/api/articles/a3'
        before = client.get(url, headers=headers).json()
        body = dict(mode='ai', scope=scope, locations=['content.0.paragraphs.0'],
                    instruction='Cập nhật bài theo tài liệu mới.', contentHash=before['contentHash'],
                    contentVersion=before['contentVersion'])
        response = client.post(url + '/refresh', json=body, headers=headers)
        assert response.status_code == 200, response.text
        proposal = response.json()['refreshProposal']
        assert proposal['origin'] == 'ai'
        assert proposal['requiresWriter'] is False
        paths = {change['location'] for change in proposal['changes']}
        assert paths == (set(dict(blocks(before))) if scope == 'all' else {'content.0.paragraphs.0'})
        assert client.get(url, headers=headers).json()['content'] == before['content']
        applied = client.post(url + '/refresh-approve', json={'proposalId': proposal['id']}, headers=headers)
        assert applied.status_code == 200, applied.text
        after = applied.json()
        assert after['status'] == 'review'
        for change in proposal['changes']:
            assert dict(blocks(after))[change['location']] == change['after']
        if scope == 'selected':
            assert after['title'] == before['title']
            assert after['content'][1:] == before['content'][1:]
        assert after['versions'][-1]['content'] == before['content']


def test_invalid_model_output_leaves_no_candidate(tmp_path):
    app = _published_fixture(tmp_path)
    stub = RefreshStub(fail=True)
    app.state.api_handlers.articles.ai_client = stub
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        before = client.get('/api/articles/a3').json()
        response = client.post('/api/articles/a3/refresh', json=dict(
            mode='ai', scope='selected', locations=['title'], instruction='Cập nhật tiêu đề.',
            contentHash=before['contentHash'], contentVersion=before['contentVersion']))
        assert response.status_code == 502
        assert stub.calls == 3
        after = client.get('/api/articles/a3').json()
        assert after['contentHash'] == before['contentHash']
        assert after.get('refreshProposal') == before.get('refreshProposal')


def test_model_request_releases_lock_and_rejects_stale_result(tmp_path):
    import threading
    app = _published_fixture(tmp_path)
    def concurrent_edit(payload):
        def change():
            with app.state.store.lock:
                article = next(a for a in app.state.store.state['articles'] if a['id'] == 'a3')
                article['title'] = 'Changed during generation'
        thread = threading.Thread(target=change)
        thread.start()
        thread.join(2)
        assert not thread.is_alive(), 'Model request held the workspace lock'
    app.state.api_handlers.articles.ai_client = RefreshStub(observe=concurrent_edit)
    with TestClient(app, base_url='http://localhost') as client:
        _login(client)
        before = client.get('/api/articles/a3').json()
        response = client.post('/api/articles/a3/refresh', json=dict(
            mode='ai', scope='selected', locations=['title'], instruction='Cập nhật tiêu đề.',
            contentHash=before['contentHash'], contentVersion=before['contentVersion']))
        assert response.status_code == 409


def test_model_cannot_invent_source_chunk_or_numeric_fact():
    article = dict(id='test', status='published', contentVersion=1, title='Tea', content=[])
    sources = [dict(id='s', title='Source', chunks=[dict(id='c', quote='Stored evidence.')])]
    class BadFact:
        model = 'stub'
        def json(self, **kwargs):
            return {'data': {'title': edits('Updated value 999',
                                            citations=[dict(sourceId='s', chunkId='invented')])}}
    with pytest.raises(ProviderError):
        generate_refresh(article, sources, {}, BadFact(), scope='selected', selected=['title'], instruction='Update')


def test_generated_numeric_edit_keeps_exact_evidence_pair():
    article = dict(id='test', status='published', contentVersion=1, title='Tea', excerpt='Tea',
                   content=[dict(heading='Guide', paragraphs=['Old guide'])], sourceIds=['s'])
    sources = [dict(id='s', title='New source', chunks=[dict(id='c', quote='The new price is 42.')])]
    class CitedFact:
        model = 'stub'
        def json(self, **kwargs):
            return {'data': {'content.0.paragraphs.0': edits(
                'The new price is 42.', 'Price changed in source.', [dict(sourceId='s', chunkId='c')])}}
    proposal = generate_refresh(article, sources, {}, CitedFact(), scope='selected',
                                selected=['content.0.paragraphs.0'], instruction='Update price')
    apply_refresh_proposal(article, proposal)
    assert article['content'][0]['paragraphs'][0] == 'The new price is 42. [1]'
    assert article['citations'] == [dict(location='content.0.paragraphs.0', sourceId='s', chunkId='c')]


@pytest.mark.parametrize('decision', ['approve', 'reject'])
def test_writer_submits_reviewer_decides_before_article_changes(tmp_path, decision):
    app = _published_fixture(tmp_path)
    app.state.api_handlers.articles.ai_client = RefreshStub()
    with TestClient(app, base_url='http://localhost') as client:
        _login(client, 'user')
        url = '/api/articles/a3'
        before = client.get(url).json()
        response = client.post(url + '/refresh', json=dict(
            mode='ai', scope='selected', locations=['title'], instruction='Cập nhật tiêu đề.',
            contentHash=before['contentHash'], contentVersion=before['contentVersion']))
        assert response.status_code == 200
        proposal = response.json()['refreshProposal']
        assert proposal['status'] == 'pending'
        request = {'proposalId': proposal['id']}
        assert client.post(url + '/refresh-approve', json=request).status_code == 403
        pending = client.get(url).json()
        for field in ('title', 'content', 'contentHash', 'contentVersion', 'status'):
            assert pending[field] == before[field]
        _login(client, 'user2')
        if decision == 'reject':
            request['reason'] = 'Cần bổ sung thông tin trước khi duyệt.'
        result = client.post(url + '/refresh-' + decision, json=request)
        assert result.status_code == 200
        after = result.json()
        if decision == 'approve':
            assert after['title'] == proposal['changes'][0]['after']
            assert after['contentVersion'] == before['contentVersion'] + 1
            assert after['versions'][-1]['title'] == before['title']
        else:
            for field in ('title', 'content', 'contentHash', 'contentVersion', 'status'):
                assert after[field] == before[field]


@pytest.mark.parametrize('selected', [[], ['missing'], [{}]])
def test_invalid_scope_selection_never_calls_model(selected):
    article = dict(status='published', title='Tea', content=[])
    stub = RefreshStub()
    with pytest.raises(RefreshDomainError):
        generate_refresh(article, [], {}, stub, scope='selected', selected=selected, instruction='Update')
    assert stub.calls == 0


def test_only_the_outdated_sentence_changes_and_others_keep_their_citation():
    kept = 'Trà được trồng ở  Lâm Đồng. [1]'
    tail = 'Nên bảo quản nơi khô, ở TP. Hồ Chí Minh cũng vậy. [1]'
    paragraph = f'{kept} Giá mẫu là 40 nghìn. [1] {tail}'
    article = dict(id='test', status='published', contentVersion=1, title='Tea', excerpt='Tea',
                   content=[dict(heading='Guide', paragraphs=[paragraph])], sourceIds=['old'],
                   citations=[dict(location='content.0.paragraphs.0', sourceId='old', chunkId='o')])
    old = dict(id='old', title='Old', chunks=[dict(id='o', quote='Trà được trồng ở Lâm Đồng, giá 40 nghìn.')])
    new = dict(id='new', title='New', chunks=[dict(id='n', quote='Giá mẫu hiện là 45 nghìn.')])

    class OneSentence:
        model = 'stub'
        def json(self, **request):
            sent = json.loads(request['user'])['selected']['content.0.paragraphs.0']
            assert [s['sentence'] for s in sent] == [1, 2, 3]
            assert all('[1]' not in s['text'] for s in sent)
            return {'data': {'content.0.paragraphs.0': edits(
                'Giá mẫu là 45 nghìn.', citations=[dict(sourceId='new', chunkId='n')], sentence=2)}}

    proposal = generate_refresh(article, [old, new], {}, OneSentence(), scope='selected',
                                selected=['content.0.paragraphs.0'], instruction='Cập nhật giá')
    apply_refresh_proposal(article, proposal)
    assert article['content'][0]['paragraphs'][0] == f'{kept} Giá mẫu là 45 nghìn. [2] {tail}'
    assert {(c['sourceId'], c['chunkId']) for c in article['citations']} == {('old', 'o'), ('new', 'n')}


@pytest.mark.parametrize('reply', [edits('Ý mới.', sentence=3), edits(''),
                                   {'edits': edits('A.')['edits'] * 2}])
def test_bad_sentence_edits_are_rejected(reply):
    article = dict(id='test', status='published', contentVersion=1, title='Một câu.', content=[])
    sources = [dict(id='s', title='Source', chunks=[dict(id='c', quote='Stored evidence.')])]

    class Bad:
        model = 'stub'
        def json(self, **kwargs):
            return {'data': {'title': copy.deepcopy(reply)}}

    with pytest.raises(ProviderError):
        generate_refresh(article, sources, {}, Bad(), scope='selected', selected=['title'], instruction='Update')
