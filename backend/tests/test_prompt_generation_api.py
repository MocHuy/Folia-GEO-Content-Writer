"""B03 HTTP and report coverage with an injected fixture, without network."""
import json

from backend.domains.brand.eval_prompt_generation import evaluate_prompt_generation
from backend.prompt_generation_demo import DemoPromptClient, TOPICS, demo_brand
from backend.tests.test_brand_profile_api import login, make_client, path, save


class RecordingClient(DemoPromptClient):
    def __init__(self):
        self.requests = []

    def json(self, **kwargs):
        self.requests.append(json.loads(kwargs['user']))
        return super().json(**kwargs)


def test_prompt_api_loads_pinned_profile_and_validates_before_calling(tmp_path):
    app, client = make_client(tmp_path)
    profile = demo_brand()
    save(client, profile)
    endpoint = path(profile) + '/prompts'
    assert client.post(endpoint, json={'topics': TOPICS}).status_code == 503
    stub = app.state.ai_client = RecordingClient()
    assert client.post(endpoint, json={'topics': TOPICS, 'brand': profile}).status_code == 400
    assert client.post(endpoint, json={'topics': []}).json()['error']['code'] == 'invalid_topics'
    assert client.post(path({**profile, 'version': 2}) + '/prompts', json={'topics': TOPICS}).status_code == 404
    assert stub.requests == []

    response = client.post(endpoint, json={'topics': TOPICS})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['origin'] == 'fixture'
    assert result['prompt_set']['brand_profile'] == {'id': profile['id'], 'version': 1}
    assert result['report']['passed'] and result['report']['total'] == 30
    assert set(stub.requests[0]) == {'brand_profile', 'attributes', 'topics', 'repair_issues'}
    assert client.get('/api/brand-profiles').json()['active'] is None

    login(client, 'writer')
    assert client.post(endpoint, json={'topics': TOPICS}).status_code == 403
    assert len(stub.requests) == 1


def test_admin_exposes_offline_b03_manual_review(tmp_path, monkeypatch):
    from backend.api.routers import admin

    report = {
        'providerCalls': 0,
        **{suite: {'cases': []} for suite in admin.CASE_FIELDS},
        'promptGeneration': evaluate_prompt_generation(),
    }
    report['injection']['publishToolDenied'] = True
    report_file = tmp_path / 'report.json'
    report_file.write_text(json.dumps(report), encoding='utf-8')
    monkeypatch.setattr(admin, 'EVAL_REPORT', report_file)
    _, client = make_client(tmp_path)

    response = client.get('/api/admin/evaluations')
    assert response.status_code == 200
    case, = response.json()['report']['promptGeneration']['cases']
    assert case['passed']
    assert case['input']['topics'] == TOPICS
    assert len(case['sample']['prompts']) == case['total'] == 30
    assert case['intentCounts'] == case['expected']['intentCounts']
    assert case['rubric']
    login(client, 'writer')
    assert client.get('/api/admin/evaluations').status_code == 403
