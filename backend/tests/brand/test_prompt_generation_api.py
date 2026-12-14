"""B03 HTTP and report coverage with an injected fixture, without network."""
import json

from backend.domains.brand.eval_prompt_generation import evaluate_prompt_generation
from backend.tools.demos.prompt_generation_demo import DemoPromptClient, TOPICS, demo_brand, demo_candidate
from backend.tests.brand.test_brand_profile_api import login, make_client, path, save
from backend.tests.brand.test_prompt_generation import fill_plan_axes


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
            return dict(data=fill_plan_axes(kwargs, {'groups': {intent: [
                dict(topic=row['topic'], persona=row['persona'], aspect=('Khía cạnh' if row['intent'] == 'transactional' else 'Khía cạnh pha trà của Lá Xanh') + f': mục{index+1}a mục{index+1}b mục{index+1}c',
                     answer_goal='Mục tiêu trả lời riêng ' + str(index+1))
                for index,row in enumerate(demo_candidate()['prompts']) if row['intent'] == intent]
                for intent in ('informational', 'navigational', 'commercial', 'transactional')}}), usage=None)
        if kwargs['name'] == 'prompt_quality_review':
            from backend.domains.brand.prompt_review import CRITERIA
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
    # The plan is kept locally beside the workspace file, with the owner of each navigational slot.
    saved = list((tmp_path / 'b03-plans').glob('*.json'))
    assert len(saved) == 1
    plan_record = json.loads(saved[0].read_text(encoding='utf-8'))
    assert plan_record['topics'] == TOPICS and len(plan_record['plan']) == len(plan_record['prompts']) == 30
    assert plan_record['warnings'] == []
    assert all(('owner' in row) == (row['intent'] == 'navigational') for row in plan_record['plan'])
    assert result['report']['passed'] and result['report']['total'] == 30
    assert set(stub.requests[0]) == {'attributes', 'topics', 'required_counts', 'slots', 'informational_ideas',
                                     'commercial_criteria', 'suggested_actions', 'repair_issues'}
    assert sum(len(group) for group in stub.requests[0]['slots'].values()) == 30
    assert stub.requests[0]['repair_issues'] == []
    assert set(stub.requests[2]) == {'brand_profile', 'attributes', 'topics', 'repair_issues', 'coverage_plan'}
    assert len(stub.requests[2]['coverage_plan']) == 30
    assert result['planning']['calls'] == 1
    # Questions are read twice before the set passes (borderline intents).
    assert result['planning']['review_calls'] == 1 and result['intent_review']['calls'] == 2
    assert result['quality_review']['status'] == 'accepted' and result['quality_review']['origin'] == 'fixture'
    assert client.get('/api/brand-profiles').json()['active'] is None

    login(client, 'writer')
    assert client.post(endpoint, json={'topics': TOPICS}).status_code == 403
    # Plan, intent review of plan, generation, intent review, quality review, second intent review; writer adds none.
    assert len(stub.requests) == 6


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


def test_failed_planning_keeps_the_rejected_plan_locally(tmp_path):
    from backend.api.routers.brand import save_plan
    failure = dict(error=dict(code='planning_failed', issues=[dict(code='planning_item_repeat', path='/slots/25/item')]),
                   planning=dict(calls=3, rejected_plan=[dict(slot=26, intent='transactional', item='bình kín')]),
                   trace=[dict(phase='planning', attempt=1, event='validation_failed', issues=[])], report=None)
    target = save_plan(tmp_path, 'brand-x', 2, ['A'], failure)
    record = json.loads(target.read_text(encoding='utf-8'))
    assert record['status'] == 'planning_failed' and record['plan'][0]['item'] == 'bình kín'
    assert record['error']['code'] == 'planning_failed' and len(record['trace']) == 1
    # Errors before any plan (no client, bad topics) leave nothing behind.
    assert save_plan(tmp_path, 'brand-x', 2, ['A'], dict(error=dict(code='invalid_topics'))) is None



def test_failed_generation_keeps_its_plan_and_candidate_locally(tmp_path):
    from backend.api.routers.brand import save_plan
    failure = dict(error=dict(code='invalid_output', issues=[dict(code='prompt_quality_mismatch', path='/prompts/28')]),
                   planning=dict(calls=1), report=dict(diversity_plan=[dict(slot=29, intent='transactional', item='hạt')],
                                                       quality_review=dict(judgments=[dict(id='p-29', reason='Không nêu người bán.')])),
                   candidate_prompt_set=dict(prompts=[dict(id='p-29', text='Theo dõi đơn?', intent='transactional')]),
                   trace=[dict(event='validation_failed', attempt=3)])
    record = json.loads(save_plan(tmp_path, 'brand-x', 2, ['A'], failure).read_text(encoding='utf-8'))
    assert record['status'] == 'generation_failed' and record['prompts'][0]['id'] == 'p-29'
    assert record['plan'][0]['item'] == 'hạt' and record['error']['code'] == 'invalid_output'
    assert record['quality_review']['judgments'][0]['reason'] == 'Không nêu người bán.'
