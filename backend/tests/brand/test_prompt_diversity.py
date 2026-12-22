"""Offline regressions for coverage and same-answer review, not model accuracy."""
import copy
import json
from collections import Counter

import pytest

from backend.domains.brand.prompt_diversity import coverage_plan
from backend.domains.brand.prompt_pair_review import review_pairs, MAX_PAIRS
from backend.domains.brand.prompt_generation import generate_prompts
from backend.domains.brand.prompt_generation import PromptGenerationError
from backend.domains.brand.prompt_generation import tidy_prompt_text
from backend.tools.demos.prompt_generation_demo import demo_brand, TOPICS
from backend.domains.brand.semantic_dedup import deduplicate_prompt_set
from backend.tools.demos.semantic_dedup_demo import FixtureReview
from backend.tests.brand.test_prompt_generation import Stub, DEMO_ITEMS
from backend.tests.brand.test_semantic_dedup import Vectors, Generator, MODEL, prompt_set


# Answer goals of slots the server rebuilds from their frame (rebuild_slot).
FRAME_GOALS = (('Trả lời cụ thể', 'informational'), ('Cho biết', 'navigational'),
               ('So sánh các lựa chọn', 'commercial'), ('So sánh hai loại', 'commercial'),
               ('Các bước tự', 'transactional'))


def frame_intent(goal):
    return next(intent for prefix, intent in FRAME_GOALS if goal.startswith(prefix))


class IntentStub(Stub):
    """Authored fixture labels, independent of hidden runtime assignments."""
    def __init__(self, *outputs, labels):
        super().__init__(*outputs)
        self.labels, self.intent_calls = labels, []

    def json(self, **kwargs):
        if kwargs['name'] != 'prompt_intent_review':
            return super().json(**kwargs)
        request = json.loads(kwargs['user'])
        self.intent_calls.append(request)
        # The server cuts the purpose tail of a transactional question before this call.
        for text, intent in [row for row in self.labels.items() if row[1] == 'transactional']:
            if cut := tidy_prompt_text(dict(text=text, intent=intent)):
                self.labels.setdefault(cut, intent)
        assert all('intent' not in row and 'topic' not in row for row in request['items'])
        return {'data': {'judgments': [dict(item=row['item'],
            observed_intent=self.labels.get(row.get('text', row.get('answer_goal'))) or frame_intent(row['answer_goal']),
            reason='Phân loại giả lập được viết cho ca kiểm thử.') for row in request['items']]}}


@pytest.mark.parametrize('topics', [TOPICS, ['Chọn túi', 'Bảo quản', 'Mua online']])
def test_plan_assigns_distinct_aspects_and_balances_topics_and_intents(topics):
    context = demo_brand()['attributes']
    before = copy.deepcopy(context)
    plan = coverage_plan(context, topics)
    assert len(plan) == 30
    assert len({(row['topic'], row['persona'], row['intent'], row['aspect']) for row in plan}) == 30
    assert min(Counter(row['intent'] for row in plan).values()) >= 5
    topic_counts = Counter(row['topic'] for row in plan)
    assert max(topic_counts.values()) - min(topic_counts.values()) <= 1
    assert all(row['persona'] == 'home' and context['personas'][0]['need'] in row['answer_goal'] for row in plan)
    assert context == before


def test_normal_b03_call_receives_plan_before_generation():
    value = prompt_set()
    stub = Stub({key: value[key] for key in ('brand_profile', 'topics', 'prompts')})
    result = generate_prompts(demo_brand(), TOPICS, stub)
    request = json.loads(stub.calls[0]['user'])
    assert len(request['coverage_plan']) == 30 and len(stub.calls) == 1
    assert result['report']['diversity_plan'] == request['coverage_plan']


class NearVectors(Vectors):
    def __init__(self, value):
        super().__init__()
        self.left, self.right = [row['text'] for row in value['prompts'][:2]]

    def embed(self, texts):
        result = super().embed(texts)
        if self.left in texts and self.right in texts:
            left = result['vectors'][texts.index(self.left)]
            right = result['vectors'][texts.index(self.right)]
            result['vectors'][texts.index(self.right)] = [0.8*a + 0.6*b for a, b in zip(left, right)]
        return result


class PairReview(FixtureReview):
    def __init__(self, verdict='same_answer', invalid=False):
        self.verdict, self.invalid, self.requests = verdict, invalid, []

    def json(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))
        if kwargs['name'] != 'prompt_pair_review':
            return super().json(**kwargs)
        pairs = json.loads(kwargs['user'])['pairs']
        return dict(data={'judgments': [dict(pair_id='invalid' if self.invalid else row['pair_id'],
            verdict=self.verdict, reason='Hai câu cùng yêu cầu chọn túi theo sức chứa.') for row in pairs]}, usage=None)


def run_pair_case(reviewer, *, refill=False):
    value = prompt_set()
    value['prompts'][0]['text'] = 'Túi nào đựng vừa laptop 14 inch và sách A4?'
    value['prompts'][1]['text'] = 'Chọn túi nào để mang sách A4 và laptop 14 inch đi học?'
    generator = Generator() if refill else None
    result = deduplicate_prompt_set(value, demo_brand(), NearVectors(value), embedding_model=MODEL,
        max_refills=int(refill), review_client=reviewer, generation_client=generator)
    return result, generator, value


def test_same_answer_below_cosine_threshold_is_kept_for_human_review_without_refill():
    result, generator, initial = run_pair_case(PairReview(), refill=True)
    assert result['status'] == 'needs_review' and result['prompt_set'] is None
    assert len(result['candidate_prompts']) == 30
    assert result['report']['rounds'][0]['removed'] == []
    assert initial['prompts'][1]['id'] in result['report']['kept_ids']
    assert not generator.calls
    assert result['report']['pair_review_calls'] == 1


@pytest.mark.parametrize('verdict,status', [('different_answers', 'passed'), ('uncertain', 'needs_review')])
def test_pair_decision_keeps_distinct_questions_and_blocks_uncertain_results(verdict, status):
    result, _, _ = run_pair_case(PairReview(verdict))
    assert result['status'] == status and len(result['candidate_prompts']) == 30
    assert bool(result['prompt_set']) == (status == 'passed')
    assert result['report']['final_pairs']['semantic_decisions'][0]['verdict'] == verdict


@pytest.mark.parametrize('reviewer', [None, PairReview(invalid=True)])
def test_unavailable_or_invalid_review_is_visible_and_cannot_pass(reviewer):
    result, _, _ = run_pair_case(reviewer)
    assert result['status'] == 'needs_review' and result['prompt_set'] is None
    assert result['report']['issues'][-1]['code'] == 'semantic_pairs_need_review'


def test_pair_reviews_are_cached_and_batched_with_bounded_calls():
    reviewer, cache = PairReview('different_answers'), {}
    rows = [dict(id=str(index), text='Câu hỏi ' + str(index)) for index in range(MAX_PAIRS + 1)]
    pairs = [dict(left_id='0', right_id=str(index), similarity=0.8) for index in range(1, MAX_PAIRS + 1)]
    first = review_pairs(rows, pairs, reviewer, cache)
    second = review_pairs(rows, pairs, reviewer, cache)
    assert first['calls'] == 3 and len(first['judgments']) == MAX_PAIRS
    assert second['calls'] == 0 and second['judgments'] == first['judgments']


def test_refill_plan_targets_sparse_topics_and_required_intent():
    topics = ['Chọn túi', 'Bảo quản', 'Mua online']
    kept = [dict(topic=topics[0], persona='home', intent='informational') for _ in range(20)]
    plan = coverage_plan(demo_brand()['attributes'], topics, count=3, kept=kept,
                         minimum_by_intent={'commercial': 2}, offset=1)
    assert Counter(row['intent'] for row in plan)['commercial'] >= 2
    assert all(row['topic'] != topics[0] for row in plan)


def test_refill_keeps_good_candidates_and_only_replaces_failed_subset():
    value = prompt_set()
    rows = value['prompts']
    vectors = Vectors({rows[1]['text']: rows[0]['text'], rows[3]['text']: rows[2]['text']})
    generator = Generator()
    class PartialReview(FixtureReview):
        def json(self, **kwargs):
            response = super().json(**kwargs)
            if kwargs['name'] == 'prompt_quality_review':
                for row in response['data']['judgments']:
                    if row['id'] == 'r1-0':
                        row['intent'] = 'fail'
            return response
    result = deduplicate_prompt_set(value, demo_brand(), vectors, embedding_model=MODEL,
        generation_client=generator, review_client=PartialReview(), max_refills=2)
    assert result['status'] == 'passed'
    assert [len(row['kept_ids']) for row in result['report']['rounds']] == [28, 29, 30]
    assert len(result['report']['reviews'][0]['accepted_ids']) == 1
    assert result['report']['reviews'][0]['rejected_ids'] == ['r1-0']
    second = json.loads(generator.calls[1]['user'])
    assert second['count'] == 1
    assert any(row['id'] == 'r1-1' for row in second['retained_prompts'])
    assert any(row['id'] == 'r1-0' for row in second['removed_prompts'])
    assert second['review_feedback'] == [dict(id='r1-0', failed_checks=['intent'], uncertain_checks=[])]
    assert all('topic' not in target and 'suggested_topic' in target for target in second['coverage_targets'])


@pytest.mark.parametrize('budget', [0, 1, 2])
def test_invalid_model_plan_stops_before_question_generation(budget):
    client = Stub(dict(slots=[]))
    with pytest.raises(PromptGenerationError) as error:
        generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True, max_repairs=budget)
    assert error.value.code == 'planning_failed'
    assert len(client.calls) == budget + 1
    assert error.value.repairs == budget
    assert all(call['name'] == 'brand_prompt_plan' for call in client.calls)


def test_small_refill_reserve_can_recover_despite_one_rejected_candidate():
    value = prompt_set()
    rows = value['prompts']
    vectors = Vectors({rows[1]['text']: rows[0]['text']})
    generator = Generator()
    class PartialReview(FixtureReview):
        def json(self, **kwargs):
            response = super().json(**kwargs)
            if kwargs['name'] == 'prompt_quality_review':
                response['data']['judgments'][0]['natural_clear'] = 'fail'
            return response
    result = deduplicate_prompt_set(value, demo_brand(), vectors, embedding_model=MODEL,
        generation_client=generator, review_client=PartialReview(), max_refills=2, refill_reserve=2)
    assert result['status'] == 'passed' and len(result['prompt_set']['prompts']) == 30
    assert result['report']['generator_calls'] == 1
    assert json.loads(generator.calls[0]['user'])['count'] == 3
    assert len(result['report']['reviews'][0]['rejected_ids']) == 1
    assert len(result['report']['reviews'][0]['accepted_ids']) == 1
    assert len(result['report']['reviews'][0]['reserve_not_selected_ids']) == 1


def test_grouped_planning_rejects_missing_transactional_goals_then_repairs():
    from backend.domains.brand.prompt_diversity import model_coverage_plan, PLAN_COUNTS
    groups = {intent: [dict(topic=TOPICS[0], persona='home', aspect=f'Aspect {intent} {index}' + ('' if intent == 'transactional' else ' pha trà của Lá Xanh'),
                           answer_goal=f'Goal {intent} {index}') for index in range(count)]
              for intent, count in PLAN_COUNTS.items()}
    short = copy.deepcopy(groups)
    short['transactional'].pop()
    labels = {row['answer_goal']: intent for intent, group in groups.items() for row in group}
    client = IntentStub(dict(groups=short), dict(groups=groups), labels=labels)
    slots, metadata = model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=1)
    assert Counter(row['intent'] for row in slots) == PLAN_COUNTS
    assert [row['slot'] for row in slots] == list(range(1, 31))
    assert metadata['calls'] == 2 and metadata['repairs'] == 1
    request = json.loads(client.calls[1]['user'])
    assert request['required_counts'] == PLAN_COUNTS
    assert any('transactional' in issue['path'] for issue in request['repair_issues'])
    assert client.calls[0]['schema']['properties']['groups']['properties']['transactional']['minItems'] == 6
    assert all('intent' not in row for group in groups.values() for row in group)


def authored_groups():
    from backend.domains.brand.prompt_diversity import PLAN_COUNTS
    # Transactional slots name no competitor (planning_transactional_competitor).
    return {intent: [dict(topic=TOPICS[0], persona='home',
                          aspect=f'Aspect {intent} {index}' + ('' if intent == 'transactional' else ' pha trà của Lá Xanh'),
                          answer_goal=f'Goal {intent} {index}') for index in range(count)]
            for intent, count in PLAN_COUNTS.items()}


def test_plan_repairs_only_wrong_intent_goal_and_reuses_other_classifications():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    groups = authored_groups()
    groups['commercial'][0]['answer_goal'] = 'So sánh cách phơi túi phẳng và treo để chăm sóc túi.'
    replacement = dict(groups['commercial'][0], answer_goal='So sánh hai mẫu túi trước khi mua.')
    labels = {row['answer_goal']: intent for intent, group in groups.items() for row in group}
    labels[groups['commercial'][0]['answer_goal']] = 'informational'
    labels[replacement['answer_goal']] = 'commercial'
    client = IntentStub(dict(groups=groups), dict(replacements=[replacement]), labels=labels)
    slots, metadata = model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=1)
    assert [call['name'] for call in client.calls] == ['brand_prompt_plan', 'brand_prompt_plan_replacements']
    assert slots[18]['intent'] == 'commercial' and slots[18]['answer_goal'] == replacement['answer_goal']
    request = json.loads(client.calls[1]['user'])
    assert len(request['repair_slots']) == 1 and len(request['retained_goals']) == 29
    assert request['repair_issues'][0]['actual'] == 'informational'
    # Every slot is written by the model, so all 30 are reviewed once; the repair adds one.
    assert [len(call['items']) for call in client.intent_calls] == [30, 1]
    assert metadata['review_calls'] == 2 and metadata['repairs'] == 1
    assert groups['commercial'][0]['answer_goal'] != replacement['answer_goal']


def test_generated_intent_drift_is_repaired_without_rewriting_good_questions():
    from backend.tools.demos.prompt_generation_demo import demo_candidate
    candidate = demo_candidate()
    groups = {intent: [dict(topic=row['topic'], persona=row['persona'], aspect=f'Aspect {index}' + ('' if intent == 'transactional' else ' pha trà của Lá Xanh'),
                           answer_goal=f'Goal {index}') for index, row in enumerate(candidate['prompts']) if row['intent'] == intent]
              for intent in ('informational', 'navigational', 'commercial', 'transactional')}
    labels = {row['answer_goal']: intent for intent, group in groups.items() for row in group}
    labels.update({row['text']: row['intent'] for row in candidate['prompts']})
    bad = copy.deepcopy(candidate)
    bad['prompts'][18]['text'] = 'Nên phơi túi canvas trên mặt phẳng hay treo để giữ dáng?'
    labels[bad['prompts'][18]['text']] = 'informational'
    replacement = {key: candidate['prompts'][18][key] for key in ('text', 'keywords')}
    client = IntentStub(dict(groups=groups), bad, dict(replacements=[replacement]), labels=labels)
    result = generate_prompts(demo_brand(), TOPICS, client, max_repairs=1, plan_with_model=True)
    assert result['report']['passed'] and result['repairs'] == 1
    assert [call['name'] for call in client.calls] == ['brand_prompt_plan', 'brand_prompt_set', 'brand_prompt_replacements']
    payload = json.loads(client.calls[-1]['user'])
    assert payload['repair_positions'] == [19]
    feedback = payload['repair_feedback'][0]
    assert feedback['previous_text'] == bad['prompts'][18]['text']
    assert feedback['expected_intent'] == 'commercial' and feedback['observed_intent'] == 'informational'
    assert feedback['reason'] and feedback['rejected_texts'] == [bad['prompts'][18]['text']]
    assert len(payload['retained_questions']) == 29 and 'coverage_plan' not in payload
    assert client.calls[-1]['maxTokens'] <= 4000
    assert [len(call['items']) for call in client.intent_calls] == [30, 30, 1]
    assert result['prompt_set']['prompts'] == candidate['prompts']


def test_quality_review_cannot_accept_wrong_observed_intent_despite_pass_flag():
    from backend.domains.brand.prompt_review import review_candidates
    row = dict(prompt_set()['prompts'][18], text='So sánh phơi phẳng và treo túi canvas để giữ dáng?')
    class WrongIntent(FixtureReview):
        def json(self, **kwargs):
            response = super().json(**kwargs)
            response['data']['judgments'][0]['observed_intent'] = 'informational'
            return response
    result = review_candidates(demo_brand(), [], [row], WrongIntent())
    assert result['accepted_ids'] == [] and result['rejected_ids'] == [row['id']]
    assert result['judgments'][0]['intent'] == 'fail'


def test_refill_report_only_accepts_candidate_after_pair_review():
    value = prompt_set()
    vector = Vectors({value['prompts'][1]['text']: value['prompts'][0]['text']})
    class RefillPairVectors:
        def embed(self, texts):
            result = vector.embed(texts)
            if len(vector.calls) > 1:
                left = result['vectors'][0]
                right = result['vectors'][-1]
                result['vectors'][-1] = [0.8*a + 0.6*b for a, b in zip(left, right)]
            return result
    result = deduplicate_prompt_set(value, demo_brand(), RefillPairVectors(), embedding_model=MODEL,
        generation_client=Generator(), review_client=PairReview('same_answer'), max_refills=1)
    assert result['status'] == 'needs_review'
    report = result['report']['reviews'][0]
    assert len(report['quality_accepted_ids']) == 1
    assert report['accepted_ids'] == []
    assert report['duplicate_ids'] == []
    assert report['pending_ids'] == report['quality_accepted_ids']
    assert report['novelty_status'] == 'needs_review'
    assert report['quality_status'] == 'accepted' and report['status'] == 'needs_review'


def test_pair_review_resume_only_calls_remaining_five_pairs_and_sanitizes_error():
    from backend.domains.brand.prompt_pair_review import review_pairs
    from backend.contracts.llm_contracts import ProviderError
    rows = [dict(id=str(index), text='Câu ' + str(index)) for index in range(30)]
    pairs = [dict(left_id='0', right_id=str(index), similarity=0.8) for index in range(1, 30)]
    class ThirdFails(PairReview):
        def json(self, **kwargs):
            if len(self.requests) == 2:
                raise ProviderError('timeout_read', 'private response secret')
            return super().json(**kwargs)
    cache = {}
    first = review_pairs(rows, pairs, ThirdFails('different_answers'), cache)
    assert first['status'] == 'failed' and len(first['judgments']) == 24
    assert len(first['missing_pairs']) == 5
    assert first['error'] == dict(code='timeout_read', http_status=None, batch_size=5, schema_issues=[])
    assert 'secret' not in json.dumps(first)
    reviewer = PairReview('different_answers')
    second = review_pairs(rows, pairs, reviewer, cache)
    assert second['status'] == 'reviewed' and len(second['judgments']) == 29
    assert second['calls'] == 1 and not second['missing_pairs']
    assert len(json.loads(reviewer.requests[0]['user'])['pairs']) == 5


def test_resume_checkpoint_after_refill_does_not_regenerate_candidates():
    value = prompt_set()
    base = Vectors({value['prompts'][1]['text']: value['prompts'][0]['text']})
    class AfterRefillVectors:
        def embed(self, texts):
            result = base.embed(texts)
            if len(base.calls) > 1:
                a, b = result['vectors'][0], result['vectors'][-1]
                result['vectors'][-1] = [0.8*x + 0.6*y for x,y in zip(a,b)]
            return result
    generator = Generator()
    failed = deduplicate_prompt_set(value, demo_brand(), AfterRefillVectors(), embedding_model=MODEL,
        generation_client=generator, review_client=PairReview(invalid=True), max_refills=1)
    checkpoint = failed['report']['resume_checkpoint']
    assert checkpoint['round'] == 1 and len(generator.calls) == 1
    resumed = deduplicate_prompt_set(value, demo_brand(), AfterRefillVectors(), embedding_model=MODEL,
        generation_client=None, review_client=PairReview('different_answers'), max_refills=1,
        resume_checkpoint=checkpoint)
    assert resumed['status'] == 'passed' and len(generator.calls) == 1
    assert resumed['report']['generator_calls'] == 1


@pytest.mark.parametrize('cached', [False, True])
def test_cross_intent_same_answer_requires_review_even_when_resuming(cached):
    rows = [dict(id='a', text='How to clean?', intent='informational'),
            dict(id='b', text='Where is the cleaning guide?', intent='navigational')]
    pair = dict(left_id='a', right_id='b', similarity=0.82)
    cache = {('a', 'b'): dict(pair, verdict='same_answer', reason='Same guide')} if cached else {}
    result = review_pairs(rows, [pair], PairReview(), cache)
    assert result['calls'] == (0 if cached else 1)
    assert result['judgments'][0]['verdict'] == 'uncertain'
    assert cache['a', 'b']['guard'] == 'different_intents'
    assert cache['a', 'b']['model_verdict'] == 'same_answer'


def test_invalid_pair_schema_exposes_safe_path_without_provider_output():
    result = review_pairs([dict(id='a'), dict(id='b')],
                          [dict(left_id='a', right_id='b', similarity=0.8)], PairReview(invalid=True), {})
    assert result['status'] == 'failed'
    assert result['error']['schema_issues'] == [
        dict(code='schema_enum', path='/judgments/0/pair_id', keyword='enum')]
    assert 'output' not in result['error']


def test_cross_intent_pair_is_kept_in_provisional_set():
    value = prompt_set()
    # The embedding fixture nominates only this pair; they have different intents.
    value['prompts'][0]['intent'] = 'informational'
    value['prompts'][1]['intent'] = 'navigational'
    result = deduplicate_prompt_set(value, demo_brand(), NearVectors(value), embedding_model=MODEL,
                                   max_refills=0, review_client=PairReview())
    assert result['status'] == 'needs_review'
    assert result['prompt_set'] is None
    assert len(result['candidate_prompts']) == 30
    assert not result['report']['rounds'][0]['removed']


def test_old_same_intent_duplicate_cache_requires_confirmation_without_model_call():
    rows = [dict(id='a', intent='informational'), dict(id='b', intent='informational')]
    pair = dict(left_id='a', right_id='b', similarity=0.81)
    reviewer = PairReview()
    result = review_pairs(rows, [pair], reviewer, {('a', 'b'): dict(pair, verdict='same_answer', reason='Same guide')})
    assert result['calls'] == 0 and not reviewer.requests
    assert result['judgments'][0]['verdict'] == 'uncertain'
    assert result['judgments'][0]['guard'] == 'stale_pair_policy'


def test_pair_cache_outside_current_shortlist_cannot_remove_a_question():
    value = prompt_set()
    a, _, c = value['prompts'][:3]
    result = deduplicate_prompt_set(value, demo_brand(), NearVectors(value), embedding_model=MODEL,
        max_refills=0, review_client=PairReview('different_answers'), pair_cache_seed=[
            dict(left_id=a['id'], right_id=c['id'], similarity=0.1, verdict='same_answer',
                 reason='Saved from another shortlist', policy_revision=2)])
    assert result['status'] == 'passed'
    assert c['id'] in result['report']['kept_ids']


@pytest.mark.parametrize('score,expected', [(0.799, 'passed'), (0.8, 'needs_review'), (0.899, 'needs_review'), (0.9001, 'not_passed')])
def test_unified_cosine_boundaries_control_removal_and_model_review(score, expected):
    import math
    value = prompt_set()
    class BoundaryVectors:
        def embed(self, texts):
            response = Vectors().embed(texts)
            a, b = response['vectors'][:2]
            response['vectors'][1] = [score*x + math.sqrt(1-score**2)*y for x,y in zip(a,b)]
            return response
    reviewer = PairReview()
    result = deduplicate_prompt_set(value, demo_brand(), BoundaryVectors(), embedding_model=MODEL,
                                   max_refills=0, review_client=reviewer)
    assert result['status'] == expected
    assert len(result['candidate_prompts']) == (29 if score >= 0.9 else 30)
    assert len(reviewer.requests) == (1 if 0.8 <= score < 0.9 else 0)
    assert all(pair['similarity'] >= 0.9 for round_ in result['report']['rounds'] for pair in round_['removed'])


def test_pairs_outside_model_budget_remain_visible_and_block_saving():
    import math
    value = prompt_set()
    class ManyNearVectors:
        def embed(self, texts):
            return dict(model=MODEL, usage=None, vectors=[
                [math.sqrt(0.81)] + [math.sqrt(0.19) if i == j else 0 for j in range(len(texts))]
                for i in range(len(texts))])
    result = deduplicate_prompt_set(value, demo_brand(), ManyNearVectors(), embedding_model=MODEL,
                                   max_refills=0, review_client=PairReview('different_answers'))
    assert result['status'] == 'needs_review' and len(result['candidate_prompts']) == 30
    assert result['report']['final_pairs']['unreviewed_pair_count'] > 0
    assert any(pair['verdict'] == 'uncertain' for pair in result['report']['final_pairs']['semantic_decisions'])
    assert result['report']['generator_calls'] == 0


def near_pairs(count, short):
    """Questions 0..count-1 are near question 0 of their own group of three; `short` rows repeat an earlier one."""
    import math

    class Grouped:
        def __init__(self): self.known = {}
        def embed(self, texts):
            vectors = []
            for text in texts:
                index = self.known.setdefault(text, len(self.known))
                group, member = (index // 10, index % 10) if index < count else (90, index)
                vector = [0.0] * 200
                vector[group] = math.sqrt(0.81) if index < count else 0.0
                vector[100 + (member + group * 10 if index < count else index)] = math.sqrt(0.19) if index < count else 1.0
                if index in short:
                    vector = [0.0] * 200
                    vector[0], vector[101] = math.sqrt(0.81), math.sqrt(0.19)
                vectors.append(vector)
            return dict(model=MODEL, usage=None, vectors=vectors)
    return Grouped()


def test_pairs_over_the_review_limit_wait_one_round_while_the_set_still_needs_questions():
    """Food run 20/12/2026: 26 questions left, 38 close pairs, 36 reviewed a round. The two unread pairs ended the
    run with all three refills unused. They are read in the next round; saved decisions cost no call again."""
    value = prompt_set()
    reviewer, generator = PairReview('different_answers'), Generator()
    result = deduplicate_prompt_set(value, demo_brand(), near_pairs(30, {2}), embedding_model=MODEL, generation_client=generator,
                                    review_client=reviewer, max_refills=3, replace_repeats=True)
    reviews = result['report']['pair_reviews']
    assert reviews[0]['shortlisted_count'] > MAX_PAIRS and len(reviews[0]['judgments']) == MAX_PAIRS
    assert result['report']['generator_calls'] >= 1 and all(row['calls'] <= 3 for row in reviews)
    asked = [tuple(sorted((j['left_id'], j['right_id']))) for j in reviews[1]['judgments']]
    assert len(asked) > MAX_PAIRS, 'the pairs left over are read on top of the saved decisions'
    if result['status'] == 'passed':
        assert result['report']['final_pairs'].get('unreviewed_pair_count', 0) == 0


def test_pairs_never_reviewed_still_block_a_set_a_person_works_on():
    value = prompt_set()
    generator = Generator()
    result = deduplicate_prompt_set(value, demo_brand(), near_pairs(30, {2}), embedding_model=MODEL, generation_client=generator,
                                    review_client=PairReview('different_answers'), max_refills=3)
    assert result['status'] == 'needs_review' and generator.calls == []


@pytest.mark.parametrize('unchanged', [False, True])
def test_five_commercial_questions_receive_feedback_and_unchanged_repair_stops_early(unchanged):
    from backend.tools.demos.prompt_generation_demo import demo_candidate
    candidate = demo_candidate()
    groups = {intent: [dict(topic=row['topic'], persona=row['persona'], aspect=f'Aspect {index}' + ('' if intent == 'transactional' else ' pha trà của Lá Xanh'),
                           answer_goal=f'Goal {index}') for index, row in enumerate(candidate['prompts']) if row['intent'] == intent]
              for intent in ('informational', 'navigational', 'commercial', 'transactional')}
    labels = {row['answer_goal']: intent for intent, group in groups.items() for row in group}
    labels.update({row['text']: row['intent'] for row in candidate['prompts']})
    bad = copy.deepcopy(candidate)
    indices = list(range(18, 23))
    for index in indices:
        # "mua" keeps the form rule commercial_without_purchase_signal out of this intent test.
        # The planned item stays in the text so only the intent check fails.
        item = DEMO_ITEMS['commercial'][index - 18]
        bad['prompts'][index]['text'] = f'Thong tin dac diem su dung rieng cho {item} cau {index} khi mua la gi?'
        labels[bad['prompts'][index]['text']] = 'informational'
    replacements = [{key: (bad if unchanged else candidate)['prompts'][index][key] for key in ('text', 'keywords')} for index in indices]
    client = IntentStub(dict(groups=groups), bad, dict(replacements=replacements), labels=labels)
    if unchanged:
        with pytest.raises(PromptGenerationError) as failure:
            generate_prompts(demo_brand(), TOPICS, client, max_repairs=2, plan_with_model=True)
        assert failure.value.attempts == 2
        assert failure.value.report['stopped_reason'] == 'unchanged_intent_repair'
        assert len(failure.value.report['intent_diagnostics']) == 5
        assert all(row['reason'] and row['text'] for row in failure.value.report['intent_diagnostics'])
        assert [len(call['items']) for call in client.intent_calls] == [30, 30]
    else:
        result = generate_prompts(demo_brand(), TOPICS, client, max_repairs=2, plan_with_model=True)
        assert result['prompt_set']['prompts'] == candidate['prompts']
        assert [len(call['items']) for call in client.intent_calls] == [30, 30, 5]
    request = json.loads(client.calls[-1]['user'])
    assert request['repair_positions'] == [19, 20, 21, 22, 23]
    assert len(request['repair_feedback']) == 5 and len(request['retained_questions']) == 25
    assert all(row['expected_intent'] == 'commercial' and row['observed_intent'] == 'informational' for row in request['repair_feedback'])
    assert client.calls[-1]['maxTokens'] == 1750
    assert len(client.calls) == 3


def test_human_confirmation_cannot_bypass_strict_cosine_acceptance():
    value = prompt_set()
    a,b = value['prompts'][:2]
    result = deduplicate_prompt_set(value, demo_brand(), Vectors({b['text']:a['text']}),
        embedding_model=MODEL, max_refills=0, review_client=PairReview('different_answers'),
        pair_decisions=[dict(left=a, right=b, origin='human_review')])
    assert result['status'] != 'passed' and result['prompt_set'] is None
    assert len(result['candidate_prompts']) == 29
    assert result['report']['final_pairs']['all_pairs_below_threshold'] is True


def test_coverage_plan_retries_read_timeout_within_shared_attempt_limit():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    from backend.contracts.llm_contracts import ProviderError
    groups=authored_groups()
    labels={row['answer_goal']:intent for intent,rows in groups.items() for row in rows}
    class TimedPlan(IntentStub):
        requests=0
        def json(self,**kwargs):
            if kwargs['name']=='brand_prompt_plan':
                self.requests+=1
                if self.requests==1: raise ProviderError('timeout_read','fixture timeout')
            return super().json(**kwargs)
    client=TimedPlan(dict(groups=groups),labels=labels)
    slots,report=model_coverage_plan(demo_brand()['attributes'],TOPICS,client,max_repairs=1)
    assert len(slots)==30 and client.requests==2 and report['calls']==2
    assert report['repairs']==0 and report['transport_retries']==1
    assert report['trace'][0]['event']=='transport_retry'


def test_coverage_plan_timeout_does_not_retry_forever():
    from backend.domains.brand.prompt_diversity import model_coverage_plan, CoveragePlanError
    from backend.contracts.llm_contracts import ProviderError
    class Timeout:
        calls=0
        def json(self,**kwargs):
            self.calls+=1
            raise ProviderError('timeout_read','fixture timeout')
    client=Timeout()
    with pytest.raises(CoveragePlanError) as error:
        model_coverage_plan(demo_brand()['attributes'],TOPICS,client,max_repairs=2)
    assert client.calls==3 and error.value.attempts==3
    assert error.value.provider_error.code=='timeout_read'


def test_planning_prompt_has_no_industry_specific_example():
    # UC01 full (05/12/2026): the example "Tìm trang so sánh mức rang ..." was copied into a
    # notebook brand plan ("so sánh mức rang ... các loại sổ").
    from backend.domains.brand.prompt_diversity import PLANNING_SYSTEM, PLAN_FIXES
    from backend.domains.brand.prompt_generation import SYSTEM, RATIO_REPAIR_SYSTEM, REPAIR_FIXES
    text = ' '.join([PLANNING_SYSTEM, SYSTEM, RATIO_REPAIR_SYSTEM, *PLAN_FIXES.values(), *REPAIR_FIXES.values()]).lower()
    for word in ('mức rang', 'cà phê', 'hạt rang', 'vật liệu'):
        assert word not in text, word


def test_refill_plan_skips_balancing_intent_to_avoid():
    # Web B04 (05/12/2026): 29 kept rows, brand budget used up; the third
    # balancing slot was navigational and every refill named the brand or lost the target.
    topics = ['Chọn hạt', 'Pha chế', 'Mua online']
    counts = dict(commercial=6, navigational=6, informational=12, transactional=5)
    kept = [dict(topic=topics[i % 3], persona='home', intent=intent)
            for intent, n in counts.items() for i in range(n)]
    plan = coverage_plan(demo_brand()['attributes'], topics, count=3, kept=kept,
                         minimum_by_intent={}, avoid_intents=('navigational',))
    assert 'navigational' not in {row['intent'] for row in plan}
    required = coverage_plan(demo_brand()['attributes'], topics, count=1, kept=kept,
                             minimum_by_intent={'navigational': 1}, avoid_intents=('navigational',))
    assert [row['intent'] for row in required] == ['navigational']


def nav_slots(owners_topics):
    slots = [dict(intent='informational', topic=t, persona='p', aspect=f'Khía cạnh {i}', answer_goal=f'Mục tiêu {i}')
             for i, t in enumerate(['A', 'B'] * 6)]
    for i, (owner, topic) in enumerate(owners_topics):
        slots.append(dict(intent='navigational', topic=topic, persona='p', owner=owner,
                          aspect=f'Trang {i} của {owner}', answer_goal=f'Mở trang {i}'))
    return slots


@pytest.mark.parametrize('text', [
    'Trang chọn hạt cà phê để pha cold brew của Đồi Nâu Legend ở đâu?',
    'Nên chọn hạt rang mức nào để pha cold brew?',
])
def test_topic_purpose_phrase_passes_question_form_rules(text):
    from backend.domains.brand.prompt_generation import prompt_form_issues
    from backend.tools.demos.prompt_generation_demo import demo_brand
    brand = demo_brand()
    brand['attributes']['competitors'] = ['Đồi Nâu Legend']
    codes = {i['code'] for i in prompt_form_issues([dict(id='p1', text=text, intent='informational')], brand)}
    assert not codes & {'appended_purpose_clause', 'heading_style_question', 'double_question_word'}


def test_distinct_transactional_actions_pass():
    from backend.domains.brand.prompt_diversity import transactional_repeat_issues
    aspects = ['Đặt mua sổ A5', 'Thanh toán đơn sổ A6', 'Hủy đơn đặt sổ chấm', 'Theo dõi đơn sổ lịch tuần',
               'Gửi yêu cầu đổi trả sổ bìa cứng', 'Đổi địa chỉ giao cho đơn sổ A5']
    assert transactional_repeat_issues([dict(intent='transactional', aspect=a) for a in aspects]) == []


def test_informational_aspects_with_the_same_option_pair_are_flagged():
    # Web B03 11/12/2026: "Mức xay thô hay mịn phù hợp" and "So sánh độ xay thô và mịn" shared
    # 2 of 6 words (Jaccard 0.33) yet asked the same thing.
    from backend.domains.brand.prompt_diversity import informational_overlap_issues, contrast_pairs
    topic = 'Độ xay cà phê cho cold brew'
    rows = [dict(intent='informational', topic=topic, aspect=a) for a in (
        'Mức xay thô hay mịn phù hợp cho cold brew', 'Tỉ lệ cà phê và nước cho cold brew',
        'So sánh độ xay thô và mịn cho cold brew')]
    assert informational_overlap_issues(rows) == [
        dict(code='planning_informational_overlap', path='/slots/2/aspect', expected=1)]
    # Words of the topic name are not options: "cà phê và nước" keeps only non-topic words.
    assert contrast_pairs(rows[1]['aspect'], topic) == set()
    # Another topic may reuse the pair.
    rows[2]['topic'] = 'Bảo quản cold brew sau khi pha'
    assert informational_overlap_issues(rows) == []


def test_informational_aspects_that_only_swap_a_product_are_flagged():
    from backend.domains.brand.prompt_diversity import informational_overlap_issues, PLAN_FIXES
    topic = 'Thay nút áo'
    rows = [dict(intent='informational', topic=topic, aspect=a) for a in (
        'Cách đo đường kính lỗ khuy để chọn nút gốm 4 lỗ cho áo',
        'Cách đo đường kính lỗ khuy để chọn nút gốm dẹt cho áo',
        'Phân biệt nút phủ men và nút mộc về độ bền khi giặt')]
    assert informational_overlap_issues(rows) == [
        dict(code='planning_informational_overlap', path='/slots/1/aspect', expected=1)]
    # The same words in another topic or another intent are not an overlap.
    rows[1]['topic'] = 'Khác'
    assert informational_overlap_issues(rows) == []
    rows[1].update(topic=topic, intent='commercial')
    assert informational_overlap_issues(rows) == []
    assert '{expected}' in PLAN_FIXES['planning_informational_overlap']


def test_an_aspect_held_inside_another_of_the_same_topic_is_an_overlap():
    from backend.domains.brand.prompt_diversity import informational_overlap_issues
    topic = 'Bảo quản cold brew sau khi pha'
    rows = [dict(intent='informational', topic=topic, aspect='Phương pháp bảo quản cold brew trong bình kín kín'),
            dict(intent='informational', topic=topic, aspect='Thời gian cold brew có thể dùng sau khi pha'),
            dict(intent='informational', topic=topic, aspect='Cách bảo quản cold brew trong bình kín')]
    assert informational_overlap_issues(rows) == [
        dict(code='planning_informational_overlap', path='/slots/2/aspect', expected=1)]
    # Two short aspects that are equal after numbers are dropped keep the old size rule.
    same = [dict(intent='informational', topic=topic, aspect=f'Khía cạnh {i}') for i in range(3)]
    assert informational_overlap_issues(same) == []


def test_repaired_slot_that_drifts_to_another_intent_is_caught_while_a_repair_is_left():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    # Fifth web run 10/12/2026: a repair turned two commercial slots into page lookups; the
    # intent review ran only on the last attempt and the whole B03 run stopped.
    groups = authored_groups()
    labels = {row['answer_goal']: intent for intent, rows in groups.items() for row in rows}
    labels[groups['informational'][1]['answer_goal']] = 'commercial'
    drifted = dict(groups['informational'][1], aspect='Tìm trang câu hỏi thường gặp của một đối thủ',
                   answer_goal='Chỉ ra trang câu hỏi thường gặp trên website của một đối thủ.')
    fixed_info = dict(groups['informational'][1], aspect='Cách kiểm tra lá trà còn thơm sau nhiều tuần',
                      answer_goal='Giải thích các dấu hiệu cho biết lá trà còn giữ mùi thơm.')
    labels.update({drifted['answer_goal']: 'navigational', fixed_info['answer_goal']: 'informational'})
    client = IntentStub(dict(groups=groups), dict(replacements=[drifted]), dict(replacements=[fixed_info]), labels=labels)
    slots, meta = model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=2)
    assert meta['repairs'] == 2 and slots[1]['answer_goal'] == fixed_info['answer_goal']
    second = [t for t in meta['trace'] if t.get('attempt') == 2 and t.get('event') == 'validation_failed'][0]
    assert {i['code'] for i in second['issues']} == {'intent_semantic_mismatch'}


def test_prompts_sent_to_the_model_carry_no_product_of_one_industry():
    # 11/12/2026: "bình thủy tinh và bình nhựa" in the writer prompt; 19 of 289 stored buying
    # questions compared glass and plastic, across coffee and bottled water sets.
    import re
    from backend.domains.brand.prompt_diversity import PLANNING_SYSTEM, PLAN_FIXES
    from backend.domains.brand.prompt_generation import SYSTEM, RATIO_REPAIR_SYSTEM, REPAIR_FIXES
    from backend.domains.brand.prompt_intent import INTENT_POLICY, WRITING_GUIDANCE
    text = ' '.join([PLANNING_SYSTEM, SYSTEM, RATIO_REPAIR_SYSTEM, INTENT_POLICY, *PLAN_FIXES.values(),
                     *REPAIR_FIXES.values(), *WRITING_GUIDANCE.values()]).casefold()
    for word in ('thủy tinh', 'cold brew', 'phin', 'cà phê', 'mức rang', 'hạt', 'máy xay', 'trang công thức'):
        assert not re.search(r'(?<!\w)' + word + r'(?!\w)', text), word


@pytest.mark.parametrize('topic, choosing', [
    ('Chọn kem chống nắng cho da dầu', True), ('Lựa chọn sổ tay cho ghi chép hằng ngày', True),
    ('Mua máy lọc nước cho căn hộ nhỏ', True), ('So sánh tai nghe có dây cho học trực tuyến', True),
    ('Bảo quản sổ giấy khỏi ẩm', False), ('Thay lõi lọc máy lọc nước', False), ('Chọnlọc', False),
])
def test_choosing_topics_keep_only_axes_about_the_choice(topic, choosing):
    # B03 11/12/2026: "Nhiệt độ phòng khi pha ảnh hưởng thế nào đến việc chọn hạt cà phê pha sáng?".
    from backend.domains.brand.prompt_diversity import topic_axes, INFORMATIONAL_AXES, OFF_CHOICE_AXES
    axes = topic_axes(topic)
    assert (not OFF_CHOICE_AXES & set(axes)) == choosing
    assert len(axes) == (len(INFORMATIONAL_AXES) - len(OFF_CHOICE_AXES) if choosing else len(INFORMATIONAL_AXES))




def test_model_plan_is_called_once_and_labels_are_bound_from_the_plan():
    value = prompt_set()
    candidate = {key: value[key] for key in ('brand_profile', 'topics', 'prompts')}
    slots = [dict(slot=index+1, topic=row['topic'], persona=row['persona'], intent=row['intent'],
        aspect=('Khía cạnh' if row['intent'] == 'transactional' else 'Khía cạnh pha trà của Lá Xanh')
               + f': mục{index+1}a mục{index+1}b mục{index+1}c', answer_goal='Nội dung trả lời riêng ' + str(index+1))
        for index, row in enumerate(value['prompts'])]
    bad = copy.deepcopy(candidate)
    bad['prompts'][0]['intent'] = 'commercial'
    groups = {intent: [{key: row[key] for key in ('aspect', 'answer_goal')} for row in slots if row['intent'] == intent]
              for intent in ('informational', 'navigational', 'commercial', 'transactional')}
    labels = {row['answer_goal']: row['intent'] for row in slots}
    labels.update({row['text']: row['intent'] for row in value['prompts']})
    client = IntentStub(dict(groups=groups), bad, labels=labels)
    result = generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True)
    assert [row['name'] for row in client.calls] == ['brand_prompt_plan', 'brand_prompt_set']
    assert result['planning']['calls'] == 1 and result['repairs'] == 0
    plan = result['report']['diversity_plan']
    # The model wrote every goal; the server added slot numbers, owners and the brand budget.
    assert [row['answer_goal'] for row in plan] == [row['answer_goal'] for row in slots]
    assert [row['slot'] for row in plan] == list(range(1, 31))
    assert [row.get('owner') for row in plan if row['intent'] == 'navigational'] == ['Mộc Trà'] * 3 + ['Lá Xanh'] * 3
    assert sum(row['brand_name_allowed'] for row in plan) == 3
    assert not any(key in row for row in plan for key in ('axis', 'item', 'action', 'criterion', 'question_form', 'source'))
    assert result['prompt_set']['prompts'][0]['intent'] == 'informational'
    assert bad['prompts'][0]['intent'] == 'commercial'
    assert result['prompt_set']['prompts'][1:] == candidate['prompts'][1:]
    request = json.loads(client.calls[0]['user'])
    assert request['suggested_actions'] and request['commercial_criteria'] and request['informational_ideas']
    assert all(set(row) <= {'slot', 'intent', 'topic', 'persona', 'persona_need', 'owner'}
               for group in request['slots'].values() for row in group)


def test_duplicate_plan_goals_get_a_repair_and_are_never_rewritten_by_the_server():
    from backend.domains.brand.prompt_diversity import model_coverage_plan, CoveragePlanError, PLAN_COUNTS
    groups = {intent: [dict(aspect=f'Aspect {index}' + (' pha trà của Lá Xanh' if intent == 'navigational' else ' pha trà'),
                            answer_goal=f'Goal {intent} {index}') for index in range(count)]
              for intent, count in PLAN_COUNTS.items()}
    groups['informational'][1] = dict(groups['informational'][0])
    labels = {row['answer_goal']: intent for intent, rows in groups.items() for row in rows}
    labels['Mục tiêu khác'] = 'informational'
    client = IntentStub(dict(groups=groups), labels=labels)
    with pytest.raises(CoveragePlanError) as failure:
        model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=0)
    assert len(client.calls) == 1 and failure.value.slots[1]['aspect'] == groups['informational'][0]['aspect']
    assert dict(code='planning_duplicate_goal', path='/slots/1/answer_goal', expected=1) in failure.value.issues
    replacement = dict(aspect='Aspect riêng pha trà', answer_goal='Mục tiêu khác')
    client = IntentStub(dict(groups=groups), dict(replacements=[replacement]), labels=labels)
    slots, meta = model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=1)
    assert meta['repairs'] == 1 and slots[1]['aspect'] == replacement['aspect']
    request = json.loads(client.calls[1]['user'])
    assert request['repair_feedback'][0]['failed_checks'] == ['planning_duplicate_goal']


def test_initial_plan_prompt_states_commercial_purchase_rule():
    # Web trials 05/12/2026: 6/9 runs planned commercial goals as "hiểu khác biệt để chọn",
    # which the intent review rejected; the rule was only sent on repair.
    from backend.domains.brand.prompt_diversity import PLANNING_SYSTEM
    assert 'commercial: quyết định chọn mua' in PLANNING_SYSTEM and 'nói thẳng việc mua' in PLANNING_SYSTEM
    assert '"hiểu khác biệt để chọn' in PLANNING_SYSTEM


def test_transactional_slots_with_the_same_action_are_flagged_with_a_free_action():
    # Web B03 (06/12/2026): p-025/p-027 both asked where to order and p-026/p-028
    # both how to pay; only the product differed.
    from backend.domains.brand.prompt_diversity import check_coverage_slots, transactional_action, PLAN_FIXES
    slots = nav_slots([('Góc Vở', 'A'), ('Sổ Mây', 'B'), ('Trang Nhỏ', 'A'), ('Góc Vở', 'B'), ('Sổ Mây', 'A'), ('Trang Nhỏ', 'B')])
    aspects = ['Đặt mua phin cà phê cho lần pha đầu', 'Thanh toán đơn đặt phin cà phê',
               'Đặt mua hạt rang trung', 'Thanh toán đơn đặt hạt cà phê',
               'Theo dõi đơn đặt phin', 'Gửi yêu cầu đổi trả hạt cà phê đã mua']
    start = len(slots)
    slots += [dict(intent='transactional', topic='AB'[i % 2], persona='p', aspect=a, answer_goal=f'Giao dịch {i}')
              for i, a in enumerate(aspects)]
    issues = [i for i in check_coverage_slots(slots, ['A', 'B'], (), (), [['Góc Vở'], ['Sổ Mây'], ['Trang Nhỏ']])
              if i['code'] == 'planning_transactional_repeat']
    assert issues == [
        dict(code='planning_transactional_repeat', path=f'/slots/{start + 2}/aspect', expected=start + 1,
             used='đặt mua', action='đặt giao nhanh trong ngày'),
        dict(code='planning_transactional_repeat', path=f'/slots/{start + 3}/aspect', expected=start + 2,
             used='thanh toán', action='đặt số lượng lớn')]
    # Priority: an order mentioned inside another action does not count as ordering.
    assert transactional_action('Hủy đơn đặt sổ giấy chấm') == 'hủy đơn'
    assert transactional_action('Thanh toán đơn đặt mua nút gốm 4 lỗ') == 'thanh toán'
    assert transactional_action('Theo dõi đơn đặt mua nút gốm') == 'theo dõi đơn'
    assert transactional_action('Đặt lại sổ A5 đã mua trước đó') == 'đặt lại đơn đã mua'
    text = PLAN_FIXES['planning_transactional_repeat'].format(expected=25, used='đặt mua', action='hủy đơn',
                                                              owner='', brand='X')
    assert 'Vị trí 25' in text and '"hủy đơn"' in text


def test_transactional_slots_and_questions_do_not_name_a_competitor():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    from backend.domains.brand.prompt_generation import prompt_form_issues, tidy_prompt_text
    # Fifth web run 10/12/2026: all six transactional slots ordered "trên website của <đối thủ>".
    groups = authored_groups()
    groups['transactional'][0]['aspect'] = 'Đặt mua ấm trà trên website của Lá Xanh'
    replacement = dict(aspect='Đặt mua ấm trà qua mạng', answer_goal=groups['transactional'][0]['answer_goal'])
    labels = {row['answer_goal']: intent for intent, rows in groups.items() for row in rows}
    client = IntentStub(dict(groups=groups), dict(replacements=[replacement]), labels=labels)
    slots, meta = model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=2)
    assert slots[24]['aspect'] == replacement['aspect'] and meta['repairs'] == 1
    request = json.loads(client.calls[1]['user'])
    assert request['repair_feedback'][0]['failed_checks'] == ['planning_transactional_competitor']
    brand = demo_brand()
    rows = [dict(id='p-25', intent='transactional', topic=TOPICS[0], text='Làm sao hủy đơn đặt ấm trà trên website của Lá Xanh?'),
            dict(id='p-26', intent='transactional', topic=TOPICS[0], text='Làm sao hủy đơn đặt ấm trà chưa giao?'),
            dict(id='p-14', intent='navigational', topic=TOPICS[0], text='Trang hướng dẫn pha trà của Lá Xanh ở đâu?')]
    assert [i['prompt_id'] for i in prompt_form_issues(rows, brand) if i['code'] == 'transactional_names_competitor'] == ['p-25']
    # The server no longer removes the name itself; the repair rewrites the question.
    assert tidy_prompt_text(rows[0]) is None


@pytest.mark.parametrize('products,kind', [
    (['Sửa xe đạp'], 'service'), (['Bảo dưỡng xe máy', 'Thuê xe đạp'], 'service'),
    (['Sổ A5 kẻ dòng'], 'goods'), (['Dầu gội thảo mộc', 'Kem chăm sóc da'], 'goods'),
    (['Khóa học pha chế', 'Hạt cà phê rang'], 'mixed'),
    (['bảo dưỡng định kỳ', 'thay lốp', 'sửa phanh', 'vệ sinh xích'], 'service'),
    (['Bàn chải vệ sinh', 'Thay thế mực bút'], 'goods'),
])
def test_offer_kind_reads_what_the_brand_sells(products, kind):
    from backend.domains.brand.prompt_diversity import offer_kind
    assert offer_kind(dict(products=products)) == kind


def test_service_brand_gets_service_actions_without_delivery():
    # Multi-industry check 12/12/2026: goods actions ("đặt giao nhanh") do not fit a repair shop.
    from backend.domains.brand.prompt_diversity import (purchase_suggestions, transactional_action,
                                                        SERVICE_ACTIONS, transactional_repeat_issues)
    actions, criteria = purchase_suggestions(dict(products=['Sửa xe đạp']))
    assert actions == SERVICE_ACTIONS and 'thời gian thực hiện' in criteria
    assert not {'đặt giao nhanh', 'đặt số lượng lớn', 'mua tại cửa hàng'} & {transactional_action(a) for a in actions}
    assert len({transactional_action(a) for a in actions}) == len(actions)
    slots = [dict(intent='transactional', aspect='đặt lịch hẹn sửa phanh'),
             dict(intent='transactional', aspect='đặt lịch hẹn thay lốp')]
    issue = transactional_repeat_issues(slots, actions)[0]
    assert issue['used'] == 'đặt lịch hẹn' and issue['action'] == 'đặt cọc trước'
    # No products named: the description decides.
    assert purchase_suggestions(dict(products=[], description='Tiệm sửa xe đạp'))[0] == SERVICE_ACTIONS


def test_plan_request_shows_suggestions_for_the_brand_kind():
    from backend.domains.brand.prompt_diversity import model_coverage_plan, SERVICE_ACTIONS

    class Stop(Exception):
        pass

    class Client:
        def json(self, **kwargs):
            raise Stop(json.loads(kwargs['user']))

    context = dict(name='Bánh Xe', aliases=[], products=['Sửa xe đạp'], description=None,
                   competitors=[dict(id='c1', name='Xe Nhanh', aliases=[])],
                   personas=[dict(id='p1', name='Người đi làm', need='Xe chạy ổn định')], product_type_terms=[])
    with pytest.raises(Stop) as sent:
        model_coverage_plan(context, ['Giữ xe đạp chạy êm'], Client())
    payload = sent.value.args[0]
    assert payload['suggested_actions'] == list(SERVICE_ACTIONS)
    assert 'gói hoặc loại dịch vụ' in payload['commercial_criteria']


def test_buying_slots_avoid_topics_that_cannot_hold_them():
    # Trials 13/12/2026: order questions under a brewing and a water topic failed the review in both tries.
    from backend.domains.brand.prompt_diversity import buying_pool
    from backend.domains.brand.prompt_generation import off_topic_buying
    topics = ['Trà thảo mộc cho người mới', 'Cách hãm trà đúng vị', 'Bảo quản trà đã mở túi']
    assert buying_pool(topics) == topics[:1]
    assert buying_pool(topics[1:]) == topics[1:]
    water, tools = 'Nước dùng để pha trà', 'Dụng cụ pha trà cơ bản'
    assert buying_pool([water, tools]) == [water, tools] and buying_pool([water, tools], [water]) == [tools]
    # One topic left without an alternative keeps its questions.
    assert buying_pool([water], [water]) == [water]
    rows = [dict(id=str(i), intent=intent, topic=topic) for i, (intent, topic) in enumerate(
        [('transactional', water), ('commercial', water), ('transactional', tools), ('informational', tools),
         ('informational', tools)])]
    failure = dict(candidate_prompt_set=dict(prompts=rows), report=dict(quality_review=dict(
        judgments=[dict(id=row['id'], useful_on_topic='fail') for row in rows])))
    assert off_topic_buying(failure) == [water] and off_topic_buying({'report': None}) == []


def test_buying_slots_go_to_buying_topics_when_there_are_some():
    # Multi-topic check 12/12/2026: buying questions under a storage topic do not fit it.
    from backend.domains.brand.prompt_diversity import slot_skeleton, buying_topic
    context = dict(name='B', aliases=[], products=[], personas=[dict(id='p1', need='x'), dict(id='p2', need='y')],
                   competitors=[dict(id=f'c{i}', name=n, aliases=[]) for i, n in enumerate(['Q', 'H', 'G'])])
    topics = ['Chọn mứt gừng làm quà Tết.', 'Bảo quản mứt và gừng sấy.', 'Dùng trà gừng khi trời lạnh.']
    assert [buying_topic(t) for t in topics] == [True, False, False]
    slots = slot_skeleton(context, topics)
    assert {r['topic'] for r in slots if r['intent'] in ('commercial', 'transactional')} == {topics[0]}
    assert Counter(r['topic'] for r in slots if r['intent'] == 'informational') == {t: 4 for t in topics}
    assert Counter(r['persona'] for r in slots if r['intent'] == 'transactional') == {'p1': 3, 'p2': 3}
    # No buying topic: every topic keeps its share.
    plain = slot_skeleton(context, ['Pha phin tại nhà.', 'Bảo quản hạt.'])
    assert Counter(r['topic'] for r in plain if r['intent'] == 'commercial') == {'Pha phin tại nhà.': 3,
                                                                                 'Bảo quản hạt.': 3}


def test_multi_topic_slots_come_in_topic_blocks():
    # Runs 12/12/2026: the planner wrote topic by topic while slots rotated T1, T2, T3, T1...
    from backend.domains.brand.prompt_diversity import slot_skeleton
    context = dict(name='B', aliases=[], products=[], personas=[dict(id='p1', need='x'), dict(id='p2', need='y')],
                   competitors=[dict(id=f'c{i}', name=n, aliases=[]) for i, n in enumerate(['Q', 'H', 'G'])])
    topics = ['Chọn A.', 'Bảo quản B.', 'Dùng C.']
    slots = slot_skeleton(context, topics)
    informational = [r['topic'] for r in slots if r['intent'] == 'informational']
    assert informational == [topics[0]] * 4 + [topics[1]] * 4 + [topics[2]] * 4
    assert all(Counter(r['persona'] for r in slots if r['intent'] == 'informational' and r['topic'] == t)
               == {'p1': 2, 'p2': 2} for t in topics)
    # Navigational slots still rotate, so the brand's three pages cover every topic.
    assert [r['topic'] for r in slots if r['intent'] == 'navigational'][:3] == topics
    # One topic: the persona still alternates as before.
    single = slot_skeleton(context, ['Chọn A.'])
    assert [r['persona'] for r in single if r['intent'] == 'informational'][:4] == ['p1', 'p2', 'p1', 'p2']


def test_capitalised_brand_name_is_not_its_everyday_lowercase_phrase():
    # Runs 12/12/2026 blocks-r1a and r2a: the service brand Bánh Xe failed planning_brand_budget
    # on plain aspects about wheels ("vệ sinh bánh xe sau khi đi mưa").
    from backend.domains.brand.prompt_diversity import check_coverage_slots, plan_mentions
    from backend.domains.brand.brand_names import proper_name
    assert proper_name('Bánh Xe') and not proper_name('banhxe')
    assert not plan_mentions('Cách vệ sinh bánh xe sau khi đi mưa', ['Bánh Xe'])
    assert not plan_mentions('Bánh xe kêu khi đạp thì làm sao', ['Bánh Xe'])
    assert plan_mentions('Bảng giá thay lốp của Bánh Xe', ['Bánh Xe'])
    assert plan_mentions('Tiệm BÁNH XE có sửa tại nhà không', ['Bánh Xe'])
    # Run 12/12/2026 v3-r1-food: the model lowered one word of the name and the question passed.
    assert plan_mentions('Mứt gừng Bà Hạ khác mứt gừng khác thế nào', ['Mứt Gừng Bà Hạ'])
    assert not plan_mentions('Mứt gừng bà hạ nhiệt thế nào', ['Mứt Gừng Bà Hạ'])
    # A name written without capitals cannot be told apart and is matched ignoring case.
    assert plan_mentions('Trang của Banhxe ở đâu', ['banhxe'])
    slots = [dict(intent='informational', topic='A', persona='p', aspect='Cách vệ sinh bánh xe sau khi đi mưa',
                  answer_goal='Giữ bánh xe không gỉ.'),
             dict(intent='informational', topic='A', persona='p', aspect='Dịch vụ của Bánh Xe gồm những gì',
                  answer_goal='Liệt kê dịch vụ.')]
    codes = [(i['code'], i['path']) for i in check_coverage_slots(slots, ['A'], ['Bánh Xe'])
             if i['code'] == 'planning_brand_budget']
    assert codes == [('planning_brand_budget', '/slots/1/aspect')]


THREE_TOPICS = ['Chọn ấm pha trà.', 'Bảo quản trà khô.', 'Pha trà khi trời lạnh.']


def echoed_groups(context, topics):
    """A plan whose items name the slot and topic they were written for, all in place."""
    from backend.domains.brand.prompt_diversity import slot_skeleton, PLAN_COUNTS
    groups = {intent: [] for intent in PLAN_COUNTS}
    for row in slot_skeleton(context, topics):
        number, intent = row['slot'], row['intent']
        owner = f' của {row["owner"]}' if row.get('owner') else ''
        groups[intent].append(dict(slot=number, topic=row['topic'], aspect=f'Aspect {intent} {number}{owner}',
                                   answer_goal=f'Goal {intent} {number}'))
    return groups


def goal_labels(*groups):
    return {row['answer_goal']: intent for group in groups for intent, rows in group.items() for row in rows}


def test_items_written_out_of_topic_order_are_moved_without_a_repair():
    # Run 12/12/2026 sig-r2b: two aspects per topic in turn while the slots came in blocks of four.
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    context = demo_brand()['attributes']
    groups = echoed_groups(context, THREE_TOPICS)
    rows = groups['informational']
    order = [0, 1, 4, 5, 8, 9, 2, 3, 6, 7, 10, 11]
    groups['informational'] = [dict(rows[source], slot=position + 1) for position, source in enumerate(order)]
    written_for = {row['aspect']: row['topic'] for row in groups['informational']}
    client = IntentStub(dict(groups=groups), labels=goal_labels(groups))
    slots, meta = model_coverage_plan(context, THREE_TOPICS, client, max_repairs=0)
    assert meta['calls'] == 1 and meta['repairs'] == 0
    assert all(row['topic'] == written_for[row['aspect']] for row in slots[:12])
    assert Counter(row['topic'] for row in slots[:12]) == {topic: 4 for topic in THREE_TOPICS}
    assert [row['slot'] for row in slots] == list(range(1, 31))
    assert [t['event'] for t in meta['trace']] == ['slots_reordered_by_topic']


def test_too_many_items_for_one_topic_are_sent_back_for_that_slot_only():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    context = demo_brand()['attributes']
    groups = echoed_groups(context, THREE_TOPICS)
    fixed = dict(groups['informational'][5])
    groups['informational'][5].update(topic=THREE_TOPICS[0], aspect='Aspect ấm đất')
    still_wrong = dict(fixed, topic=THREE_TOPICS[2], aspect='Aspect trời lạnh')
    client = IntentStub(dict(groups=groups), dict(replacements=[still_wrong]), dict(replacements=[fixed]),
                        labels=goal_labels(groups))
    slots, meta = model_coverage_plan(context, THREE_TOPICS, client, max_repairs=2)
    assert meta['repairs'] == 2 and slots[5]['topic'] == THREE_TOPICS[1] and slots[5]['aspect'] == fixed['aspect']
    request = json.loads(client.calls[1]['user'])
    assert [row['slot'] for row in request['repair_slots']] == [6]
    assert request['repair_feedback'][0]['failed_checks'] == ['planning_topic_mismatch']
    assert all(topic in request['repair_feedback'][0]['fixes'][0] for topic in THREE_TOPICS[:2])
    assert json.loads(client.calls[2]['user'])['repair_issues'] == [
        dict(code='planning_topic_mismatch', path='/slots/5/aspect', used=THREE_TOPICS[2])]


def test_repairs_returned_in_another_order_follow_their_slot_number():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    context = demo_brand()['attributes']
    good = echoed_groups(context, THREE_TOPICS)
    groups = copy.deepcopy(good)
    for index in (1, 5):
        groups['informational'][index]['aspect'] = '...'
    client = IntentStub(dict(groups=groups),
                        dict(replacements=[good['informational'][5], good['informational'][1]]), labels=goal_labels(good))
    slots, meta = model_coverage_plan(context, THREE_TOPICS, client, max_repairs=1)
    assert meta['repairs'] == 1
    assert [slots[i]['aspect'] for i in (1, 5)] == [good['informational'][i]['aspect'] for i in (1, 5)]


def test_navigational_item_moves_only_to_a_slot_of_the_owner_it_names():
    from backend.domains.brand.prompt_diversity import place_by_topic
    skeleton = [dict(slot=1, intent='navigational', topic='A', owner='Lá Xanh'),
                dict(slot=2, intent='navigational', topic='B', owner='Mộc Trà'),
                dict(slot=3, intent='navigational', topic='A', owner='Mộc Trà')]
    written = [dict(slot=2, topic='A', aspect='Trang của Mộc Trà', answer_goal='1'),
               dict(slot=3, topic='B', aspect='Trang khác của Mộc Trà', answer_goal='2'),
               dict(slot=1, topic='A', aspect='Trang của Lá Xanh', answer_goal='3')]
    slots, strays = place_by_topic(skeleton, written)
    assert [row['answer_goal'] for row in slots] == ['3', '2', '1'] and strays == {}


def test_one_topic_plan_keeps_the_short_output():
    from backend.domains.brand.prompt_diversity import model_coverage_plan, TOPIC_ECHO_SYSTEM
    groups = authored_groups()
    for topics, plan, echoed in ((TOPICS[:1], groups, False),
                                 (THREE_TOPICS, echoed_groups(demo_brand()['attributes'], THREE_TOPICS), True)):
        client = IntentStub(dict(groups=plan), labels=goal_labels(plan))
        model_coverage_plan(demo_brand()['attributes'], topics, client, max_repairs=0)
        item = client.calls[0]['schema']['properties']['groups']['properties']['informational']['items']
        assert (TOPIC_ECHO_SYSTEM in client.calls[0]['system']) is echoed
        assert list(item['properties'])[:2] == (['slot', 'topic'] if echoed else ['aspect', 'answer_goal'])


def test_words_of_the_topic_are_not_a_purchase_action():
    # Run 12/12/2026 plan-r2: "làm quà" in the topic made every buying aspect one repeated action.
    from backend.domains.brand.prompt_diversity import transactional_repeat_issues
    topic = 'Chọn mứt gừng làm quà Tết.'
    aspects = ['Đặt giao nhanh trong ngày cho mứt gừng làm quà Tết', 'Áp mã giảm giá khi mua mứt gừng làm quà Tết',
               'Mua mứt gừng làm quà Tết tại cửa hàng']
    slots = [dict(intent='transactional', topic=topic, aspect=aspect) for aspect in aspects]
    assert transactional_repeat_issues(slots) == []
    slots.append(dict(slots[0], aspect='Giao nhanh hộp quà ba món'))
    assert [issue['path'] for issue in transactional_repeat_issues(slots)] == ['/slots/3/aspect']
    # Under another topic a gift is still an action of its own.
    gifts = [dict(intent='transactional', topic='Chọn ấm', aspect=f'Đặt {item} làm quà') for item in ('ấm', 'chén')]
    assert len(transactional_repeat_issues(gifts)) == 1


def test_owner_named_only_in_the_goal_is_enough_unless_the_aspect_names_someone_else():
    from backend.domains.brand.prompt_diversity import check_coverage_slots
    row = dict(intent='navigational', topic='T', persona='p', owner='Hạt Nâu', aspect='Hướng dẫn pha phin',
               answer_goal='Tìm tài liệu của Hạt Nâu về pha phin.')
    def owner_issues(**change):
        return [i for i in check_coverage_slots([dict(row, **change)], ['T'], ['Mây Rang'], (),
                                                [['Hạt Nâu'], ['Phin Sớm']]) if i['code'] == 'planning_navigational_owner']
    assert owner_issues() == []
    assert owner_issues(aspect='Hướng dẫn pha phin của Phin Sớm') and owner_issues(answer_goal='Tìm tài liệu pha phin.')


def test_one_topic_repairs_follow_the_slot_they_name():
    # Run 12/12/2026 plan-r2 injection: replacements came back in another order and swapped intents.
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    good = authored_groups()
    groups = copy.deepcopy(good)
    groups['informational'][2]['aspect'] = groups['transactional'][1]['aspect'] = '...'
    swapped = [dict(good['transactional'][1], slot=26), dict(good['informational'][2], slot=3)]
    client = IntentStub(dict(groups=groups), dict(replacements=swapped), labels=goal_labels(good))
    slots, meta = model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=1)
    assert meta['repairs'] == 1
    assert slots[2]['aspect'] == good['informational'][2]['aspect']
    assert slots[25]['aspect'] == good['transactional'][1]['aspect']


@pytest.mark.parametrize('count', [35, 36, 37, 38, 90])
def test_every_close_pair_is_read_once_over_the_rounds(count):
    """At most MAX_PAIRS new pairs a round, and a decided pair neither takes a place nor is asked again."""
    from backend.domains.brand.prompt_pair_review import shortlist_pairs
    rows = [dict(id=f'q{index}', text=f'Câu {index}') for index in range(count + 1)]
    near = [dict(left_id='q0', right_id=f'q{index}', similarity=.95 - index / 1000) for index in range(1, count + 1)]
    decided, rounds = {}, []
    while len(decided) < count:
        chosen, total = shortlist_pairs(rows, [[0]] * len(rows), lambda *_: 0, near, decided)
        unread = [(pair['left_id'], pair['right_id']) for pair in chosen if (pair['left_id'], pair['right_id']) not in decided]
        assert total == count and 0 < len(unread) <= MAX_PAIRS
        decided.update(dict.fromkeys(unread, 'different_answers'))
        rounds.append(len(unread))
    assert sum(rounds) == count and len(rounds) == -(-count // MAX_PAIRS)


BUTTONS = ['nút tròn 2 lỗ 5000 đồng', 'nút 4 lỗ 6000 đồng', 'nút dẹt 7000 đồng', 'nút phủ men 8000 đồng', 'nút màu mộc 4000 đồng']
BUTTON_TOPIC = 'Chọn, sử dụng và mua nút gốm để may áo.'


@pytest.mark.parametrize('left,right,same', [
    # Run 22/12/2026, narrow industry: one question about measuring, asked for four products.
    ('Làm sao đo đường kính lỗ khuy để chọn nút tròn 2 lỗ vừa áo?', 'Đo đường kính lỗ khuy trên áo cũ thế nào để chọn nút dẹt khớp kích thước?', True),
    ('Làm sao đo đường kính lỗ khuy để chọn nút tròn 2 lỗ vừa áo?', 'Đo lỗ khuy như thế nào để chọn nút phủ men có đường kính phù hợp?', True),
    ('Làm sao đo đường kính lỗ khuy để chọn nút tròn 2 lỗ vừa áo?', 'Làm sao đo lỗ khuy để chọn nút màu mộc đúng kích thước may vào áo?', True),
    # Another task about another product, the same product twice, and a comparison of products.
    ('Làm sao đo đường kính lỗ khuy để chọn nút tròn 2 lỗ vừa áo?', 'Bảo quản nút phủ men thế nào để không bị vỡ?', False),
    ('Làm sao đo lỗ khuy để chọn nút dẹt?', 'Đo lỗ khuy thế nào để chọn nút dẹt?', False),
    ('Nút dẹt và nút phủ men khác nhau thế nào khi may áo khoác?', 'Nút màu mộc và nút tròn 2 lỗ khác nhau thế nào khi may áo khoác?', False)])
def test_one_task_asked_for_another_product_is_marked(left, right, same):
    from backend.domains.brand.prompt_diversity import product_phrases, same_task_other_product
    assert same_task_other_product(left, right, BUTTON_TOPIC, product_phrases(BUTTONS)) is same


def test_a_plan_repair_names_another_task_instead_of_another_product():
    from backend.domains.brand.prompt_diversity import informational_overlap_issues, minor_plan_issues, topic_axes, PLAN_FIXES
    rows = [dict(intent='informational', topic=BUTTON_TOPIC, aspect=aspect) for aspect in (
        'Cách đo đường kính lỗ khuy để chọn nút gốm tròn 2 lỗ phù hợp', 'Cách đo lỗ khuy để chọn nút phủ men vừa kích thước',
        'Cách bảo quản nút gốm để không bị vỡ', 'Cách đo để chọn nút màu mộc vừa lỗ khuy')]
    issues = informational_overlap_issues(rows, products=BUTTONS)
    assert [(i['code'], i['path'], i['expected']) for i in issues] == [
        ('planning_product_swap', '/slots/1/aspect', 1), ('planning_product_swap', '/slots/3/aspect', 1)]
    # Each slot is offered its own angle, so two repairs do not land on one idea again.
    assert len({i['axis'] for i in issues}) == 2 and {i['axis'] for i in issues} <= set(topic_axes(BUTTON_TOPIC))
    assert '{axis}' in PLAN_FIXES['planning_product_swap']
    # Left over after the repairs, it is a warning: the pair review still reads the written questions.
    assert minor_plan_issues(issues)


def test_pairs_that_only_swap_a_product_are_read_whatever_their_cosine():
    from backend.domains.brand.prompt_pair_review import shortlist_pairs
    rows = [dict(id=key) for key in ('a', 'b', 'c')]
    pairs, total = shortlist_pairs(rows, rows, lambda left, right: .5, [], same_task=lambda left, right: right['id'] == 'b')
    assert [(pair['left_id'], pair['right_id'], pair['similarity']) for pair in pairs] == [('a', 'b', .5)] and total == 1
    assert shortlist_pairs(rows, rows, lambda left, right: .5, []) == ([], 0)


def test_the_dedup_step_marks_only_questions_to_learn_from_on_one_topic():
    from backend.domains.brand.semantic_dedup import same_task_pairs
    marked = same_task_pairs(dict(attributes=dict(products=BUTTONS)))
    row = lambda text, intent='informational', topic=BUTTON_TOPIC: dict(text=text, intent=intent, topic=topic)
    first, second = 'Đo lỗ khuy thế nào để chọn nút dẹt?', 'Đo lỗ khuy thế nào để chọn nút phủ men?'
    assert marked(row(first), row(second))
    assert not marked(row(first), row(second, topic='Bảo quản nút gốm')) and not marked(row(first, 'commercial'), row(second, 'commercial'))
    assert not same_task_pairs(dict(attributes={}))(row(first), row(second))
