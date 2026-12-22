"""Generation, saving and dedup as one server job, with stub clients and no network."""
import json
import threading

import pytest

from backend.api import prompt_jobs
from backend.contracts.llm_contracts import ProviderError
from backend.tools.demos.prompt_generation_demo import TOPICS, demo_brand
from backend.tests.brand.test_brand_profile_api import login, make_client, path, save
from backend.tests.brand.test_prompt_generation_api import RecordingClient

LATEST = '/api/prompt-jobs/latest'


class HeldClient(RecordingClient):
    """Waits on the first call so a test can look at the job while it runs."""

    def __init__(self):
        super().__init__()
        self.reached, self.release = threading.Event(), threading.Event()

    def json(self, **kwargs):
        self.reached.set()
        assert self.release.wait(20)
        return super().json(**kwargs)


@pytest.fixture
def room(tmp_path):
    app, client = make_client(tmp_path)
    profile = demo_brand()
    save(client, profile)
    runs = []

    def dedup(body, user, fresh=False):
        assert fresh, 'a generated set replaces its own repeats'
        runs.append(body)
        return dict(id='run-1', status='passed')
    app.state.b04.run = dedup
    return app, client, profile, runs


def start(client, profile, **body):
    return client.post(path(profile) + '/prompt-jobs', json={'topics': TOPICS, **body})


def wait(app):
    app.state.prompt_jobs.thread.join(30)
    assert not app.state.prompt_jobs.thread.is_alive()


def test_job_finishes_without_the_page_and_saves_once(room):
    app, client, profile, runs = room
    assert client.get(LATEST).json() == {'job': None}
    stub = app.state.ai_client = HeldClient()
    first = start(client, profile)
    assert first.status_code == 202, first.text
    assert stub.reached.wait(20)
    # A reload, another page or a second click sees the same run.
    assert client.get(LATEST).json()['job']['phase'] == 'generating'
    assert start(client, profile).json()['job']['id'] == first.json()['job']['id']
    stub.release.set()
    wait(app)

    job = client.get(LATEST).json()['job']
    assert (job['phase'], job['promptCount'], job['topics']) == ('done', 30, TOPICS)
    inputs = client.get('/api/b04/inputs').json()
    assert [row['key'] for row in inputs] == [job['inputKey']]
    assert inputs[0]['set_name']
    assert len(runs) == 1 and runs[0]['input_key'] == job['inputKey'] and runs[0]['confirm_provider'] is True


def test_dedup_error_keeps_the_saved_set(room):
    app, client, profile, _ = room
    app.state.ai_client = RecordingClient()

    def broken(body, user, fresh=False):
        raise RuntimeError('embedding down')
    app.state.b04.run = broken
    start(client, profile)
    wait(app)
    job = client.get(LATEST).json()['job']
    assert job['phase'] == 'needs_review' and 'embedding down' not in json.dumps(job)
    assert len(client.get('/api/b04/inputs').json()) == 1


def test_failed_generation_reports_its_reason_and_can_be_retried(room):
    app, client, profile, runs = room
    start(client, profile)  # No model configured.
    wait(app)
    job = client.get(LATEST).json()['job']
    assert job['phase'] == 'error' and job['failure']['error']['code'] == 'client_unavailable'
    assert job['error'] == job['failure']['error']['message'] and runs == []
    app.state.ai_client = RecordingClient()
    assert start(client, profile).json()['job']['id'] != job['id']
    wait(app)
    assert client.get(LATEST).json()['job']['phase'] == 'done'


def short_of_content(code, **details):
    """A failure of a set or plan that was read and judged."""
    kept = (dict(candidate=dict(prompts=[])) if code == 'invalid_output' else
            dict(planning=dict(rejected_plan=[dict(slot=1)])))
    if code == 'invalid_output':
        kept['candidate'] = dict(prompts=[dict(id='p1', intent='informational', topic=TOPICS[0])])
    return prompt_jobs.PromptGenerationError(code, 'Bộ câu hỏi chưa đạt.', **{**kept, **details})


@pytest.mark.parametrize('failures, code, phase, calls', [
    (1, 'invalid_output', 'done', 2), (2, 'planning_failed', 'error', 2), (1, 'unsafe_input', 'error', 1)])
def test_a_set_that_fails_its_checks_is_written_again_once(room, monkeypatch, failures, code, phase, calls):
    app, client, profile, runs = room
    app.state.ai_client = RecordingClient()
    seen, write = [], prompt_jobs.generate_prompts

    def flaky(*args, **kwargs):
        seen.append(args)
        assert kwargs['avoid_buying'] == []
        if len(seen) <= failures:
            raise short_of_content(code)
        return write(*args, **kwargs)
    monkeypatch.setattr(prompt_jobs, 'generate_prompts', flaky)
    start(client, profile)
    wait(app)
    job = client.get(LATEST).json()['job']
    assert (job['phase'], len(seen), job.get('restarts', 0)) == (phase, calls, calls - 1)
    assert len(runs) == (phase == 'done') == len(client.get('/api/b04/inputs').json())


class BadReplies(RecordingClient):
    """Every reply of one step misses the schema, or cannot be read; the other steps answer normally."""
    def __init__(self, step, unreadable):
        super().__init__()
        self.step, self.unreadable, self.bad = step, unreadable, 0

    def json(self, **kwargs):
        if not kwargs['name'].startswith(self.step):
            return super().json(**kwargs)
        self.bad += 1
        if self.unreadable:
            raise ProviderError('invalid_json', 'private upstream payload')
        return dict(data={'sai': 'cau truc'}, usage=None)


@pytest.mark.parametrize('unreadable', [False, True])
@pytest.mark.parametrize('step, code', [('brand_prompt_plan', 'planning_failed'), ('brand_prompt_set', 'invalid_output')])
def test_schema_errors_get_two_corrections_and_are_then_reported(room, step, code, unreadable):
    # The assignment: a reply that misses its schema is corrected at most twice, then reported.
    app, client, profile, runs = room
    stub = app.state.ai_client = BadReplies(step, unreadable)
    start(client, profile)
    wait(app)
    job = client.get(LATEST).json()['job']
    assert stub.bad == 3
    assert (job['phase'], job.get('restarts', 0), job['failure']['error']['code']) == ('error', 0, code)
    assert job['error'] and 'private upstream' not in json.dumps(job) and runs == []


def test_only_content_that_fell_short_starts_a_new_plan():
    bad = [dict(event='validation_failed', attempt=1, issues=[], schema_invalid=True)]
    for code in ('invalid_output', 'planning_failed'):
        assert prompt_jobs.content_failure(short_of_content(code).as_dict())
        # One broken reply anywhere in the run, a provider error or an unreadable review: no new start.
        assert not prompt_jobs.content_failure(short_of_content(code, trace=bad).as_dict())
        assert not prompt_jobs.content_failure(short_of_content(code, provider_code='token_limit').as_dict())
        assert not prompt_jobs.content_failure(short_of_content(code, issues=[
            dict(code='intent_review_failed', path='/slots')]).as_dict())
        assert not prompt_jobs.content_failure(prompt_jobs.PromptGenerationError(code, 'x').as_dict())
    assert not prompt_jobs.content_failure(short_of_content('invalid_output', planning=dict(trace=bad)).as_dict())
    for code in ('intent_review_failed', 'quality_review_failed', 'provider_failed', 'unsafe_input'):
        assert not prompt_jobs.content_failure(prompt_jobs.PromptGenerationError(code, 'x').as_dict())


def test_run_cut_by_a_restart_is_reported(room):
    app, client, profile, _ = room
    jobs = app.state.prompt_jobs

    def left_behind(**fields):
        job = dict(id='old-' + str(len(fields)), topics=TOPICS, profile=dict(id=profile['id'], version=1), **fields)
        with app.state.store.connect() as db:
            db.execute('INSERT INTO prompt_jobs (id,phase,data) VALUES (?,?,?)', (job['id'], job['phase'], json.dumps(job)))
    left_behind(phase='generating')
    job = client.get(LATEST).json()['job']
    assert job['phase'] == 'error' and 'khởi động lại' in job['error']

    # Cut while filtering: the set stays and its filtering can be started again.
    app.state.ai_client = RecordingClient()
    start(client, profile)
    wait(app)
    key = client.get(LATEST).json()['job']['inputKey']
    with app.state.store.connect() as db:
        db.execute("INSERT INTO b04_runs (id,owner,token,fingerprint,input_key,status,data) VALUES ('r','admin','job-old-2','f',?,'pending',?)",
                   (key, json.dumps(dict(id='r', status='pending', input_key=key))))
    left_behind(phase='deduping', inputKey=key)
    assert client.get(LATEST).json()['job']['phase'] == 'needs_review'
    with app.state.store.connect() as db:
        status, data = db.execute("SELECT status,data FROM b04_runs WHERE id='r'").fetchone()
    assert status == 'failed' and json.loads(data)['error']['code'] == 'worker_interrupted'
    assert jobs.active is None


def test_start_checks_role_topics_and_profile(room):
    app, client, profile, _ = room
    stub = app.state.ai_client = RecordingClient()
    for topics in ([], ['a'] * 4, [' '], 'trà', ['x' * 161]):
        assert start(client, profile, topics=topics).status_code == 400
    assert start(client, profile, brand=profile).status_code == 400
    assert start(client, {**profile, 'version': 2}).status_code == 404
    login(client, 'writer')
    assert start(client, profile).status_code == 403
    assert stub.requests == [] and client.get(LATEST).json() == {'job': None}


def test_recreate_keeps_checked_rows_and_only_generates_missing_questions(tmp_path, monkeypatch):
    from backend.tools.demos.prompt_generation_demo import run_demo
    from backend.tests.brand.test_b04_workspace import Vectors

    app, client = make_client(tmp_path)
    profile = demo_brand()
    save(client, profile)
    app.state.b04.embedding_factory = Vectors
    original = run_demo()['result']['prompt_set']
    key = client.post('/api/b04/inputs', json=dict(brand=profile, prompt_set=original, origin='user_supplied')).json()['key']
    old = client.post('/api/b04/runs', json=dict(input_key=key, request_id='create-original',
        confirm_provider=True, max_refills=0)).json()
    assert old['status'] == 'passed', old
    final = old['result']['prompt_set']['prompts']
    kept = final[:-1]
    reuse = dict(sourceKey=old['output_key'], promptIds=[row['id'] for row in kept])
    assert start(client, profile, reuse={**reuse, 'sourceKey': key}).status_code == 400
    assert start(client, profile, reuse={**reuse, 'promptIds': ['not-in-old-set']}).status_code == 400

    requested = []
    def refill(brand, topics, retained, model, **kwargs):
        assert retained == kept
        requested.append(kwargs['count'])
        return dict(prompts=[dict(final[-1], id='new-question')], issues=[])

    app.state.ai_client = app.state.b04.chat = RecordingClient()
    monkeypatch.setattr(prompt_jobs, 'generate_refill_candidates', refill)
    assert start(client, profile, reuse=reuse).status_code == 202
    wait(app)
    job = client.get(LATEST).json()['job']
    assert job['phase'] == 'done', job
    assert job['reuse'] == reuse and requested == [1]
    inputs = client.get('/api/b04/inputs').json()
    fresh = next(row for row in inputs if row['key'] == job['inputKey'])
    assert fresh['prompt_set']['prompts'] == [*kept, dict(final[-1], id='new-question')]
    assert old['result']['prompt_set']['prompts'] == final


class Refill(RecordingClient):
    """Writes the scripted new questions. The readers know every text of the old set and the given labels."""

    def __init__(self, rows, *rounds, labels=None, bad=()):
        super().__init__()
        self.labels = {**{row['text']: row['intent'] for row in rows}, **(labels or {})}
        self.rounds, self.bad, self.refills, self.names = list(rounds), set(bad), [], []

    def json(self, **kwargs):
        request, name = json.loads(kwargs['user']), kwargs['name']
        self.names.append(name)
        if name == 'brand_prompt_refill':
            self.refills.append(request)
            return dict(data=dict(prompts=self.rounds.pop(0)), usage=None)
        if name == 'prompt_intent_review':
            return dict(data=dict(judgments=[dict(item=row['item'], observed_intent=self.labels[row['text']], reason='Nhãn thử.')
                                             for row in request['items']]))
        result = super().json(**kwargs)
        if name == 'prompt_quality_review':
            texts = {row['id']: row['text'] for row in request['candidates']}
            for row in result['data']['judgments']:
                if texts[row['id']] in self.bad:
                    row['useful_on_topic'] = 'fail'
        return result


def reuse_case(tmp_path, drop=1):
    """A filtered set of 30 whose first informational questions are to be written again."""
    from backend.tools.demos.prompt_generation_demo import run_demo
    from backend.tests.brand.test_b04_workspace import Vectors

    app, client = make_client(tmp_path)
    profile = demo_brand()
    save(client, profile)
    app.state.b04.embedding_factory = Vectors
    original = run_demo()['result']['prompt_set']
    key = client.post('/api/b04/inputs', json=dict(brand=profile, prompt_set=original, origin='user_supplied')).json()['key']
    old = client.post('/api/b04/runs', json=dict(input_key=key, request_id='create-original', confirm_provider=True, max_refills=0)).json()
    final = old['result']['prompt_set']['prompts']
    dropped = [row for row in final if row['intent'] == 'informational'][:drop]
    kept = [row for row in final if row not in dropped]

    def recreate(stub):
        app.state.ai_client = app.state.b04.chat = stub
        reuse = dict(sourceKey=old['output_key'], promptIds=[row['id'] for row in kept])
        assert start(client, profile, reuse=reuse).status_code == 202
        wait(app)
        job = client.get(LATEST).json()['job']
        saved = next((row for row in client.get('/api/b04/inputs').json() if row['key'] == job.get('inputKey')), None)
        return job, saved and [row for row in saved['prompt_set']['prompts'] if row not in kept]
    return recreate, final, dropped


FLIGHT = 'Mua vé máy bay đi Đà Lạt giá rẻ ở đâu?'


@pytest.mark.parametrize('labels, failed', [({FLIGHT: 'transactional'}, 'intent'), ({FLIGHT: 'informational'}, 'useful_on_topic')])
def test_a_new_question_beside_reused_ones_is_read_for_intent_and_quality(tmp_path, labels, failed):
    recreate, final, (gone,) = reuse_case(tmp_path)
    wrong = dict(gone, id='new-1', text=FLIGHT, keywords=['vé máy bay'])
    stub = Refill(final, [wrong], [dict(gone, id='new-2')], labels=labels, bad=[FLIGHT])
    job, new = recreate(stub)
    assert job['phase'] == 'done', job
    assert new == [dict(gone, id='new-2')]
    # The second request says which question was turned down and why.
    again = stub.refills[1]
    assert [row['id'] for row in again['removed_prompts']] == ['new-1']
    assert again['review_feedback'] == [dict(id='new-1', failed_checks=[failed], uncertain_checks=[])]


def test_new_questions_that_passed_are_kept_while_the_rest_are_written_again(tmp_path):
    recreate, final, gone = reuse_case(tmp_path, drop=2)
    first = [dict(gone[0], id='new-1'), dict(gone[1], id='new-2', text=FLIGHT, keywords=['vé máy bay'])]
    stub = Refill(final, first, [dict(gone[1], id='new-3')], labels={FLIGHT: 'transactional'})
    job, new = recreate(stub)
    assert job['phase'] == 'done', job
    assert [request['count'] for request in stub.refills] == [2, 1]
    assert [row['id'] for row in new] == ['new-1', 'new-3']


def test_reuse_saves_nothing_when_new_questions_keep_failing_or_cannot_be_read(tmp_path):
    recreate, final, (gone,) = reuse_case(tmp_path)
    rows = [[dict(gone, id=f'new-{n}', text=text, keywords=['vé'])] for n, text in enumerate((FLIGHT, 'Đặt vé tàu đi Huế ở đâu?', 'Đặt vé xe đi Vinh ở đâu?'))]
    stub = Refill(final, *rows, labels={row[0]['text']: 'transactional' for row in rows})
    job, new = recreate(stub)
    assert (job['phase'], new) == ('error', None) and 'ý định và chất lượng' in job['error'] and len(stub.refills) == 3
    stub = Refill(final, rows[0])  # The reader has no label for this text and fails.
    job, new = recreate(stub)
    assert (job['phase'], new) == ('error', None) and 'Chưa kiểm tra được ý định' in job['error'] and len(stub.refills) == 1


def test_pinned_questions_are_not_silently_removed_during_dedup():
    from backend.domains.brand.semantic_dedup import filter_vectors, repeated_rows

    old1 = {'id': 'old1'}
    old2 = {'id': 'old2'}
    new = {'id': 'new'}
    ids = {'old1', 'old2'}
    kept, removed, report = filter_vectors([old1, old2, new], [[1, 0], [1, 0], [1, 0]], reuse_ids=ids)
    assert kept == [old1, old2]
    assert [item['dropped_id'] for item in removed] == ['new']
    assert report['reuse_conflicts'][0]['verdict'] == 'uncertain'
    decision = [dict(left_id='old1', right_id='old2', similarity=0.85, verdict='same_answer')]
    assert repeated_rows(kept, decision, {('old1', 'old2'): decision[0]}, reuse_ids=ids) == []
