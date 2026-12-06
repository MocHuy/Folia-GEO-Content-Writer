"""B03 HTTP and report coverage with an injected fixture, without network."""
import json

from backend.domains.brand.eval_prompt_generation import evaluate_prompt_generation
from backend.prompt_generation_demo import DemoPromptClient, TOPICS, demo_brand, demo_candidate
from backend.tests.test_brand_profile_api import login, make_client, path, save


class RecordingClient(DemoPromptClient):
    def __init__(self):
        self.requests = []

    def json(self, **kwargs):
        self.requests.append(json.loads(kwargs['user']))
        if kwargs['name'] == 'prompt_intent_review':
            labels = {row['text']: row['intent'] for row in demo_candidate()['prompts']}
            labels.update({'Mục tiêu trả lời riêng ' + str(index+1): row['intent']
                           for index,row in enumerate(demo_candidate()['prompts'])})
            return dict(data={'judgments': [dict(item=row['item'],
                observed_intent=labels[row.get('text', row.get('answer_goal'))], reason='Nhãn fixture đã soạn.')
                for row in json.loads(kwargs['user'])['items']]})
        if kwargs['name'] == 'brand_prompt_plan':
            return dict(data={'groups': {intent: [
                dict(topic=row['topic'], persona=row['persona'], aspect='Khía cạnh cụ thể của Lá Xanh ' + str(index+1),
                     answer_goal='Mục tiêu trả lời riêng ' + str(index+1))
                for index,row in enumerate(demo_candidate()['prompts']) if row['intent'] == intent]
                for intent in ('informational', 'navigational', 'commercial', 'transactional')}}, usage=None)
        if kwargs['name'] == 'prompt_quality_review':
            from backend.prompt_review import CRITERIA
            return dict(data={'judgments': [dict(id=row['id'], observed_intent=row['intent'],
                **{key: 'pass' for key in CRITERIA}) for row in json.loads(kwargs['user'])['candidates']]}, usage=None)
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
    assert set(stub.requests[0]) == {'attributes', 'topics', 'target_total', 'minimum_per_intent',
                                     'observed_intent_counts', 'repair_issues', 'required_counts',
                                     'navigational_brand_slots', 'minimum_per_group'}
    assert stub.requests[0]['target_total'] == 30
    assert stub.requests[0]['minimum_per_intent'] == 5
    assert stub.requests[0]['navigational_brand_slots'] == 3
    assert stub.requests[0]['repair_issues'] == []
    assert set(stub.requests[2]) == {'brand_profile', 'attributes', 'topics', 'repair_issues', 'coverage_plan'}
    assert len(stub.requests[2]['coverage_plan']) == 30
    assert result['planning']['calls'] == 1
    assert result['planning']['review_calls'] == result['intent_review']['calls'] == 1
    assert result['quality_review']['status'] == 'accepted' and result['quality_review']['origin'] == 'fixture'
    assert client.get('/api/brand-profiles').json()['active'] is None

    login(client, 'writer')
    assert client.post(endpoint, json={'topics': TOPICS}).status_code == 403
    # Plan, intent review of plan, generation, intent review, quality review; writer adds none.
    assert len(stub.requests) == 5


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
