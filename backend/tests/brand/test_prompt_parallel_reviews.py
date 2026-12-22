"""Concurrent readers keep the B03 gates and call budget, with offline clients only."""
import copy
import json
import threading

import pytest

from backend.domains.brand.prompt_generation import PromptGenerationError, generate_prompts
from backend.tools.demos.prompt_generation_demo import TOPICS, demo_brand
from backend.contracts.llm_contracts import ProviderError
from backend.tests.brand.test_prompt_generation_api import RecordingClient


class ConcurrentReaders(RecordingClient):
    def __init__(self, failure=None):
        super().__init__()
        self.failure = failure
        self.barrier = threading.Barrier(2, timeout=3)
        self.lock = threading.Lock()
        self.seen = set()
        self.active = self.peak = 0
        self.operations = []

    def json(self, **kwargs):
        name = kwargs['name']
        payload = json.loads(kwargs['user'])
        candidate_intents = name == 'prompt_intent_review' and 'text' in payload['items'][0]
        candidate_quality = name == 'prompt_quality_review'
        with self.lock:
            self.operations.append(name)
            first = (candidate_intents or candidate_quality) and name not in self.seen
            if first:
                self.seen.add(name)
                self.active += 1
                self.peak = max(self.peak, self.active)
        try:
            if first:
                # Neither reader can finish until the other actually starts.
                self.barrier.wait()
            if ((self.failure == 'intent' and candidate_intents)
                    or (self.failure == 'quality' and candidate_quality)):
                raise ProviderError('invalid_json', 'offline unreadable review')
            return super().json(**kwargs)
        finally:
            if first:
                with self.lock:
                    self.active -= 1


def generate(client, **kwargs):
    return generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True,
                            review_quality=True, parallel_reviews=True, **kwargs)


def test_two_readers_overlap_without_extra_calls_or_changing_accepted_questions():
    baseline = RecordingClient()
    expected = generate_prompts(demo_brand(), TOPICS, baseline, plan_with_model=True, review_quality=True)
    client = ConcurrentReaders()
    brand, topics = demo_brand(), copy.deepcopy(TOPICS)
    before = copy.deepcopy((brand, topics))
    actual = generate_prompts(brand, topics, client, plan_with_model=True, review_quality=True, parallel_reviews=True)
    assert client.peak == 2 and client.active == 0
    assert len(client.operations) == len(baseline.requests) == 6
    assert actual['prompt_set']['prompts'] == expected['prompt_set']['prompts']
    assert actual['report']['passed'] and actual['report']['total'] == 30
    assert actual['quality_review']['status'] == 'accepted'
    assert actual['intent_review']['calls'] == expected['intent_review']['calls'] == 2
    assert (brand, topics) == before


@pytest.mark.parametrize('reader,code', [('intent', 'intent_review_failed'), ('quality', 'quality_review_failed')])
def test_either_reader_failing_still_blocks_the_prompt_set(reader, code):
    client = ConcurrentReaders(failure=reader)
    with pytest.raises(PromptGenerationError) as raised:
        generate(client, max_repairs=0)
    failure = raised.value.as_dict()
    assert failure['error']['code'] == code
    assert not failure['report']['passed'] or code == 'quality_review_failed'
    assert client.peak == 2 and client.active == 0
    if reader == 'intent':
        # The completed concurrent review remains in diagnostics even when intent fails.
        assert failure['report']['quality_review']['status'] == 'accepted'
    else:
        assert failure['report']['quality_review']['error']['code'] == 'review_failed'


def test_background_job_enables_parallel_readers_and_saves_only_the_accepted_set(tmp_path):
    from types import SimpleNamespace
    from backend.api.prompt_jobs import PromptJobs
    from backend.storage.workspace import Store

    store = Store(tmp_path / 'prompt-job.sqlite3')
    client = ConcurrentReaders()
    saved, runs = [], []

    def save_input(path, method, body, user):
        saved.append(body)
        return {'key': 'accepted-questions'}

    def dedup(body, user, fresh=False):
        assert fresh
        runs.append(body)
        return {'status': 'passed'}

    jobs = PromptJobs(store, SimpleNamespace(dispatch=save_input, run=dedup), None, lambda: client)
    profile = demo_brand()
    job = dict(id='parallel-job', phase='generating', topics=TOPICS,
               profile={'id': profile['id'], 'version': profile['version']})
    with store.connect() as db:
        db.execute('INSERT INTO prompt_jobs (id, phase, data) VALUES (?, ?, ?)',
                   (job['id'], job['phase'], json.dumps(job)))
    jobs.active = job['id']
    jobs.run(job, profile, '', {'username': 'fixture-owner'})
    assert jobs.latest()['phase'] == 'done'
    assert jobs.active is None and client.peak == 2
    assert len(saved) == len(runs) == 1
    assert len(saved[0]['prompt_set']['prompts']) == 30
    assert runs[0]['input_key'] == 'accepted-questions'


def test_parallel_batch_chunking_for_intents_quality_and_pairs():
    from backend.domains.brand.prompt_intent import review_intents
    from backend.domains.brand.prompt_review import review_candidates
    from backend.domains.brand.prompt_pair_review import review_pairs

    rows = [
        {'id': f'p{i + 1:02d}', 'text': f'Pha cà phê phin câu số {i + 1} thế nào?',
         'intent': 'informational', 'topic': 'Pha cà phê phin', 'persona': 'persona-1'}
        for i in range(25)
    ]

    class BatchStub:
        def __init__(self):
            self.calls = []
            self._lock = threading.Lock()

        def json(self, *, system, user, schema, name, maxTokens):
            payload = json.loads(user)
            with self._lock:
                self.calls.append((name, len(payload.get('items') or payload.get('candidates') or payload.get('pairs') or [])))
            if name == 'prompt_intent_review':
                items = payload['items']
                return {
                    'data': {'judgments': [{'item': it['item'], 'observed_intent': 'informational', 'reason': 'Hỏi cách pha.'} for it in items]},
                    'usage': {'inputTokens': 100, 'outputTokens': 50, 'totalTokens': 150},
                }
            if name == 'prompt_quality_review':
                cands = payload['candidates']
                return {
                    'data': {'judgments': [
                        {'id': c['id'], 'observed_intent': 'informational', 'intent': 'pass',
                         'natural_clear': 'pass', 'useful_on_topic': 'pass',
                         'grounded_presuppositions': 'pass', 'reason': ''}
                        for c in cands
                    ]},
                    'usage': {'inputTokens': 100, 'outputTokens': 50, 'totalTokens': 150},
                }
            if name == 'prompt_pair_review':
                pairs = payload['pairs']
                return {
                    'data': {'judgments': [{'pair_id': p['pair_id'], 'verdict': 'different_answers', 'reason': 'Khác mục tiêu.'} for p in pairs]},
                    'usage': {'inputTokens': 100, 'outputTokens': 50, 'totalTokens': 150},
                }
            raise AssertionError(name)

    stub = BatchStub()
    cache = {}
    res_i = review_intents(rows, stub, cache, batch_size=10)
    assert res_i['error'] is None and res_i['calls'] == 3 and len(res_i['judgments']) == 25

    res_q = review_candidates({'attributes': {'name': 'Cà Phê', 'aliases': [], 'products': [], 'competitors': []}}, [], rows, stub, batch_size=10)
    assert res_q['error'] is None and res_q['calls'] == 3 and len(res_q['accepted_ids']) == 25

    pairs = [{'left_id': f'p{i + 1:02d}', 'right_id': f'p{i + 2:02d}', 'similarity': 0.85} for i in range(14)]
    pair_cache = {}
    res_p = review_pairs(rows, pairs, stub, pair_cache, parallel=True)
    assert res_p['status'] == 'reviewed' and res_p['calls'] == 3 and len(res_p['judgments']) == 14
