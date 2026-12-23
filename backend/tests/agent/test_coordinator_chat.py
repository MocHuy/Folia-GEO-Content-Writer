import copy
import json

import pytest
from fastapi.testclient import TestClient

from backend.agent.content import touch
from backend.agent.coordinator import missing_fields, start_revision, request_repair
from backend.app import create_app
from backend.contracts.llm_contracts import ProviderError
from backend.tools.demos.n4_demo import FixtureClient, run_demo


def test_revision_request_is_handed_to_the_writer():
    article = {'status': 'writing', 'trace': [], 'claims': [{}], 'title': 'T'}
    request = {'kind': 'chat', 'recipient': 'supervisor', 'note': 'Rút gọn mở bài', 'actor': 'a', 'at': 'now',
               'returnStatus': 'review'}
    start_revision(article, {'brand': {'name': 'B'}}, request, kind='chat', recipient='writer')
    assert article['editorialRequest'] == {'kind': 'chat', 'note': 'Rút gọn mở bài', 'actor': 'a', 'at': 'now',
                                           'recipient': 'writer'}
    assert article['stageIndex'] == 0 and article['status'] == 'writing' and article['claims'] == []


def test_missing_json_field_is_named_and_sent_back_to_its_agent():
    error = ProviderError('invalid_output', 'bad', output={'items': [{'a': 1}]},
                          details=[{'path': 'items.0', 'rule': 'required', 'expected': ['a', 'b']}])
    assert missing_fields(error) == ['items.0.b']
    article = {'trace': []}
    assert 'items.0.b' in request_repair(article, 'fact-check', error)
    assert article['trace'][-1]['recipient'] == 'check'
    assert 'Bé Đậu' in article['trace'][-1]['message']


@pytest.mark.parametrize('action', ['answer', 'revise', 'outline', 'verify', 'review', 'research'])
def test_default_chat_goes_to_lut_who_answers_or_delegates(tmp_path, action):
    class Client(FixtureClient):
        model = 'offline-editorial'

        def for_model(self, model):
            return self

        def json(self, **request):
            if request['name'] == 'geo_coordinator_chat':
                return {'data': {'action': action, 'reply': 'Lời của Lứt.', 'query': 'cách pha trà'}, 'model': self.model, 'usage': {}}
            if request['name'] == 'geo_outline_edit':
                outline = copy.deepcopy(json.loads(request['user'])['current_outline'])
                outline['title'] = 'Pha trà theo dàn ý mới'
                return {'data': outline, 'model': self.model, 'usage': {}}
            result = super().json(**request)
            payload = json.loads(request['user'])
            if 'editorial_note' in (payload.get('feedback') or {}):
                result['data']['title'] = 'Pha trà theo khẩu vị'
            return result

    app = create_app(tmp_path / 'chat.sqlite3', Client(), tick_seconds=100)
    article = run_demo()
    article.update(id='chat', engine='ai', model=Client.model, status='review', trace=[])
    article['evidenceSources'][0].update(origin='web', originalUrl='https://example.org/tea')
    touch(article)
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    version = article['contentVersion']
    sent = client.post('/api/articles/chat/revise', json={
        'kind': 'chat', 'note': 'Rút gọn tiêu đề bài.', 'contentVersion': version,
        'contentHash': article['contentHash']})
    assert sent.status_code == 200
    app.state.tick()
    handed = [e['recipient'] for e in article['trace'] if e['node'] == 'supervisor' and e['kind'] == 'handoff']
    if action == 'answer':
        assert article['status'] == 'review' and article['contentVersion'] == version and not handed
        assert any(e['kind'] == 'chat-reply' and e['message'] == 'Lời của Lứt.' for e in article['trace'])
        assert 'agentTiming' not in article or article['agentTiming']['runId'] != article['activityId']
        return
    assert article['agentTiming']['runId'] == article['activityId']
    assert 'supervisor' in [span[0] for span in article['agentTiming']['spans']]
    assert handed[0] == {'revise': 'writer', 'outline': 'outline', 'verify': 'check',
                       'review': 'editor', 'research': 'research'}[action]
    if action == 'research':
        assert article['status'] == 'review' and 'editorialRequest' not in article, article.get('lastError')
        assert article['supplementalResearch']['rounds'][-1]['requester'] == 'supervisor'
        return
    expected = {'revise': ('writing', 0), 'outline': ('writing', 0), 'verify': ('checking', 1), 'review': ('checking', 2)}
    assert (article['status'], article['stageIndex']) == expected[action], article.get('lastError')
    if action == 'verify':
        return  # the offline client has no claim extraction reply; the recheck button stops there too
    for _ in range(12):
        if article['status'] not in ('writing', 'checking'):
            break
        app.state.tick()
    assert article['status'] == 'review', article.get('lastError')
    if action == 'revise':
        assert article['title'] == 'Pha trà theo khẩu vị' and article['contentVersion'] > version
    if action == 'outline':
        assert article['title'] == 'Pha trà theo dàn ý mới'
