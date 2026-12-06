"""Offline regressions for coverage and same-answer review, not model accuracy."""
import copy
import json
from collections import Counter

import pytest

from backend.domains.brand.prompt_diversity import coverage_plan
from backend.domains.brand.prompt_pair_review import review_pairs, MAX_PAIRS
from backend.prompt_generation import generate_prompts
from backend.prompt_generation import PromptGenerationError
from backend.prompt_generation_demo import demo_brand, TOPICS
from backend.semantic_dedup import deduplicate_prompt_set
from backend.semantic_dedup_demo import FixtureReview
from backend.tests.test_prompt_generation import Stub
from backend.tests.test_semantic_dedup import Vectors, Generator, MODEL, prompt_set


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
        assert all('intent' not in row and 'topic' not in row for row in request['items'])
        return {'data': {'judgments': [dict(item=row['item'],
            observed_intent=self.labels[row.get('text', row.get('answer_goal'))],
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


def test_model_plan_is_called_once_and_generation_repairs_wrong_slot_binding():
    value = prompt_set()
    candidate = {key: value[key] for key in ('brand_profile', 'topics', 'prompts')}
    slots = [dict(slot=index+1, topic=row['topic'], persona=row['persona'], intent=row['intent'],
        aspect='Khía cạnh cụ thể của Lá Xanh ' + str(index+1), answer_goal='Nội dung trả lời riêng ' + str(index+1))
        for index, row in enumerate(value['prompts'])]
    bad = copy.deepcopy(candidate)
    bad['prompts'][0]['intent'] = 'commercial'
    groups = {intent: [{key: row[key] for key in ('topic', 'persona', 'aspect', 'answer_goal')}
                       for row in slots if row['intent'] == intent]
              for intent in ('informational', 'navigational', 'commercial', 'transactional')}
    labels = {row['answer_goal']: row['intent'] for row in slots}
    labels.update({row['text']: row['intent'] for row in value['prompts']})
    client = IntentStub(dict(groups=groups), bad, dict(replacements=[{k:candidate['prompts'][0][k] for k in ('text','keywords')}]), labels=labels)
    result = generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True)
    assert [row['name'] for row in client.calls] == ['brand_prompt_plan', 'brand_prompt_set', 'brand_prompt_replacements']
    assert result['planning']['calls'] == 1 and result['repairs'] == 1
    # The server adds its brand-name budget to each planned slot.
    assert [{k: v for k, v in row.items() if k != 'brand_name_allowed'} for row in result['report']['diversity_plan']] == slots
    assert sum(row['brand_name_allowed'] for row in result['report']['diversity_plan']) == 3
    assert any(row['code'] == 'coverage_assignment_mismatch'
               for row in json.loads(client.calls[2]['user'])['repair_issues'])

    repaired=json.loads(client.calls[2]['user'])
    assert repaired['repair_positions']==[1]
    assert repaired['repair_targets'][0]['intent']=='informational'
    assert result['prompt_set']['prompts'][0]['intent']=='informational'
    assert bad['prompts'][0]['intent']=='commercial'
    assert result['prompt_set']['prompts'][1:]==candidate['prompts'][1:]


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
    groups = {intent: [dict(topic=TOPICS[0], persona='home', aspect=f'Aspect {intent} {index} của Lá Xanh',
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
    assert request['observed_intent_counts']['transactional'] == 5
    assert any('transactional' in issue['path'] for issue in request['repair_issues'])
    assert client.calls[0]['schema']['properties']['groups']['properties']['transactional']['minItems'] == 6
    assert all('intent' not in row for group in groups.values() for row in group)


def test_grouped_planning_does_not_accept_duplicate_goals():
    from backend.domains.brand.prompt_diversity import model_coverage_plan, PLAN_COUNTS, CoveragePlanError
    groups = {intent: [dict(topic=TOPICS[0], persona='home', aspect=f'Aspect {index} của Lá Xanh',
                           answer_goal='Cùng một mục tiêu') for index in range(count)]
              for intent, count in PLAN_COUNTS.items()}
    client = Stub(dict(groups=groups))
    with pytest.raises(CoveragePlanError) as error:
        model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=0)
    assert any(issue['code'] == 'planning_duplicate_goal' for issue in error.value.issues)
    assert len(client.calls) == 1



def authored_groups():
    from backend.domains.brand.prompt_diversity import PLAN_COUNTS
    return {intent: [dict(topic=TOPICS[0], persona='home', aspect=f'Aspect {intent} {index} của Lá Xanh',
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
    assert [len(call['items']) for call in client.intent_calls] == [30, 1]
    assert metadata['review_calls'] == 2 and metadata['repairs'] == 1
    assert groups['commercial'][0]['answer_goal'] != replacement['answer_goal']


def test_generated_intent_drift_is_repaired_without_rewriting_good_questions():
    from backend.prompt_generation_demo import demo_candidate
    candidate = demo_candidate()
    groups = {intent: [dict(topic=row['topic'], persona=row['persona'], aspect=f'Aspect {index} của Lá Xanh',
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
    from backend.prompt_review import review_candidates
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
    from backend.provider import ProviderError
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


@pytest.mark.parametrize('unchanged', [False, True])
def test_five_commercial_questions_receive_feedback_and_unchanged_repair_stops_early(unchanged):
    from backend.prompt_generation_demo import demo_candidate
    candidate = demo_candidate()
    groups = {intent: [dict(topic=row['topic'], persona=row['persona'], aspect=f'Aspect {index} của Lá Xanh',
                           answer_goal=f'Goal {index}') for index, row in enumerate(candidate['prompts']) if row['intent'] == intent]
              for intent in ('informational', 'navigational', 'commercial', 'transactional')}
    labels = {row['answer_goal']: intent for intent, group in groups.items() for row in group}
    labels.update({row['text']: row['intent'] for row in candidate['prompts']})
    bad = copy.deepcopy(candidate)
    indices = list(range(18, 23))
    for index in indices:
        # "mua" keeps the form rule commercial_without_purchase_signal out of this intent test.
        bad['prompts'][index]['text'] = f'Thong tin dac diem su dung rieng cho cau {index} khi mua la gi?'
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


def test_duplicate_goal_repair_keeps_the_other_29_slots_and_rechecks_intent():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    groups = authored_groups()
    groups['informational'][1].update({k: groups['informational'][0][k] for k in ('aspect', 'answer_goal')})
    replacement = dict(groups['informational'][1],answer_goal='Mục tiêu thay thế riêng biệt về cách sử dụng.')
    labels = {row['answer_goal']:intent for intent,rows in groups.items() for row in rows}
    labels[replacement['answer_goal']] = 'informational'
    client = IntentStub(dict(groups=groups),dict(replacements=[replacement]),labels=labels)
    slots,meta = model_coverage_plan(demo_brand()['attributes'],TOPICS,client,max_repairs=1)
    assert [call['name'] for call in client.calls] == ['brand_prompt_plan','brand_prompt_plan_replacements']
    payload = json.loads(client.calls[1]['user'])
    assert len(payload['repair_slots']) == 1 and payload['repair_slots'][0]['slot'] == 2
    assert len(payload['retained_goals']) == 29 and meta['repairs'] == 1
    assert slots[1]['answer_goal'] == replacement['answer_goal']
    original = [row for rows in groups.values() for row in rows]
    assert all(row['answer_goal'] == original[i]['answer_goal'] for i,row in enumerate(slots) if i != 1)
    assert sum(len(call['items']) for call in client.intent_calls) == 30



def test_coverage_plan_retries_read_timeout_within_shared_attempt_limit():
    from backend.domains.brand.prompt_diversity import model_coverage_plan
    from backend.provider import ProviderError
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
    from backend.provider import ProviderError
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
    # About Coffee web B04 (05/12/2026): 29 kept rows, brand budget used up; the third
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


def test_initial_plan_prompt_states_commercial_purchase_rule():
    # Web trials 05/12/2026: 6/9 runs planned commercial goals as "hiểu khác biệt để chọn",
    # which the intent review rejected; the rule was only sent on repair.
    from backend.domains.brand.prompt_diversity import PLANNING_SYSTEM
    assert 'Slot commercial là quyết định chọn MUA' in PLANNING_SYSTEM
    assert '"hiểu khác biệt để chọn' in PLANNING_SYSTEM


def test_duplicate_goal_repair_names_the_twin_slot():
    # Web trial 06/12/2026: slot 17 copied slot 13 and came back unchanged on every repair.
    from backend.domains.brand.prompt_diversity import model_coverage_plan, PLAN_COUNTS
    groups, index = {}, 0
    for intent, count in PLAN_COUNTS.items():
        groups[intent] = []
        for _ in range(count):
            groups[intent].append(dict(topic=TOPICS[index % len(TOPICS)], persona='home',
                                       aspect=f'Aspect {index} của Lá Xanh', answer_goal=f'Goal {index}'))
            index += 1
    twin = copy.deepcopy(groups)
    twin['informational'][2] = copy.deepcopy(twin['informational'][0])
    labels = {row['answer_goal']: intent for intent, group in groups.items() for row in group}
    fixed = dict(groups['informational'][2])
    client = IntentStub(dict(groups=twin), dict(replacements=[fixed]), labels=labels)
    slots, metadata = model_coverage_plan(demo_brand()['attributes'], TOPICS, client, max_repairs=1)
    request = json.loads(client.calls[1]['user'])
    feedback = request['repair_feedback'][0]
    assert feedback['position'] == 3 and feedback['failed_checks'] == ['planning_duplicate_goal']
    assert feedback['fixes'][0].startswith('Mục tiêu này trùng nguyên văn vị trí 1.')
    assert slots[2]['answer_goal'] == fixed['answer_goal']


def nav_slots(owners_topics):
    slots = [dict(intent='informational', topic=t, persona='p', aspect=f'Khía cạnh {i}', answer_goal=f'Mục tiêu {i}')
             for i, t in enumerate(['A', 'B'] * 6)]
    for i, (owner, topic) in enumerate(owners_topics):
        slots.append(dict(intent='navigational', topic=topic, persona='p',
                          aspect=f'Trang {i} của {owner}', answer_goal=f'Mở trang {i}'))
    return slots


def test_navigational_slots_do_not_repeat_owner_and_topic_when_targets_suffice():
    # About Coffee web B03 (06/12/2026): p13 and p17 both asked for Trung Nguyên Legend's
    # brewing guide in one topic; 4 competitors x 2 topics leave room for 6 distinct slots.
    from backend.domains.brand.prompt_diversity import navigational_repeat_issues
    groups = [['Trung Nguyên Legend', 'Trung Nguyen Legend'], ['Là Việt Coffee'], ['Shin Cà Phê'], ['The Coffee House']]
    pairs = [('Trung Nguyên Legend', 'A'), ('Là Việt Coffee', 'B'), ('Shin Cà Phê', 'B'), ('The Coffee House', 'A'),
             ('Trung Nguyen Legend', 'A'), ('The Coffee House', 'B')]
    slots = nav_slots(pairs)
    navigational = [i for i, r in enumerate(slots) if r['intent'] == 'navigational']
    issues = navigational_repeat_issues(slots, navigational, ['A', 'B'], ['About Coffee'], [], groups)
    # Topic A already has Trung Nguyên and The Coffee House; Là Việt is used once overall, Shin once.
    assert issues == [dict(code='planning_navigational_repeat', path=f'/slots/{navigational[4]}/aspect',
                           expected=navigational[0] + 1, owner='Là Việt Coffee')]
    # One competitor and one topic cannot give 6 distinct targets: repeats are allowed.
    assert navigational_repeat_issues(slots, navigational, ['A'], ['About Coffee'], [], groups[:1]) == []


def test_navigational_repeat_is_repairable_with_plain_fix():
    from backend.domains.brand.prompt_diversity import PLAN_FIXES
    text = PLAN_FIXES['planning_navigational_repeat'].format(expected=14, owner='Shin Cà Phê', brand='X')
    assert '"Shin Cà Phê"' in text and 'vị trí 14' in text


def test_navigational_aspect_with_purpose_tail_is_flagged():
    # UC01 B2 run 4, full brief: "Tìm trang chủ của Góc Vở để xem các loại sổ ghi bài" was
    # copied into p13 and the purpose tail survived both question repairs.
    from backend.domains.brand.prompt_diversity import check_coverage_slots, navigational_purpose, PLAN_FIXES
    slots = nav_slots([('Góc Vở', 'A'), ('Sổ Mây', 'B'), ('Trang Nhỏ', 'A'), ('Góc Vở', 'B'), ('Sổ Mây', 'A'), ('Trang Nhỏ', 'B')])
    navigational = [i for i, r in enumerate(slots) if r['intent'] == 'navigational']
    slots[navigational[3]]['aspect'] = 'Tìm trang chủ của Góc Vở để xem các loại sổ ghi bài'
    issues = check_coverage_slots(slots, ['A', 'B'], competitor_names=['Góc Vở', 'Sổ Mây', 'Trang Nhỏ'])
    assert [i for i in issues if i['code'] == 'planning_navigational_purpose'] == [
        dict(code='planning_navigational_purpose', path=f'/slots/{navigational[3]}/aspect')]
    # A method ("cách để") and non-navigational purposes are left alone.
    assert not navigational_purpose('Tìm trang hướng dẫn cách để bột không ẩm của Sổ Mây')
    slots[0]['aspect'] = 'Cách bảo quản sổ giấy để không bị nhăn'
    assert not any(i['path'] == '/slots/0/aspect' for i in check_coverage_slots(slots, ['A', 'B'],
                   competitor_names=['Góc Vở', 'Sổ Mây', 'Trang Nhỏ']))
    assert '"để ..."' in PLAN_FIXES['planning_navigational_purpose']


def test_transactional_slots_with_the_same_action_are_flagged_with_a_free_action():
    # About Coffee web B03 (06/12/2026): p-025/p-027 both asked where to order and p-026/p-028
    # both how to pay; only the product differed.
    from backend.domains.brand.prompt_diversity import check_coverage_slots, transactional_action, PLAN_FIXES
    slots = nav_slots([('Góc Vở', 'A'), ('Sổ Mây', 'B'), ('Trang Nhỏ', 'A'), ('Góc Vở', 'B'), ('Sổ Mây', 'A'), ('Trang Nhỏ', 'B')])
    aspects = ['Đặt mua phin cà phê cho lần pha đầu', 'Thanh toán đơn đặt phin cà phê',
               'Đặt mua hạt rang trung', 'Thanh toán đơn đặt hạt cà phê',
               'Theo dõi đơn đặt phin', 'Gửi yêu cầu đổi trả hạt cà phê đã mua']
    start = len(slots)
    slots += [dict(intent='transactional', topic='AB'[i % 2], persona='p', aspect=a, answer_goal=f'Giao dịch {i}')
              for i, a in enumerate(aspects)]
    issues = [i for i in check_coverage_slots(slots, ['A', 'B'], competitor_names=['Góc Vở', 'Sổ Mây', 'Trang Nhỏ'])
              if i['code'] == 'planning_transactional_repeat']
    assert issues == [
        dict(code='planning_transactional_repeat', path=f'/slots/{start + 2}/aspect', expected=start + 1,
             used='đặt mua', action='hủy đơn'),
        dict(code='planning_transactional_repeat', path=f'/slots/{start + 3}/aspect', expected=start + 2,
             used='thanh toán', action='đổi địa chỉ hoặc thời gian giao')]
    # Priority: an order mentioned inside another action does not count as ordering.
    assert transactional_action('Hủy đơn đặt sổ giấy chấm') == 'hủy đơn'
    assert transactional_action('Thanh toán đơn đặt mua nút gốm 4 lỗ') == 'thanh toán'
    assert transactional_action('Theo dõi đơn đặt mua nút gốm') == 'theo dõi đơn'
    assert transactional_action('Đặt lại sổ A5 đã mua trước đó') == 'đặt lại đơn đã mua'
    text = PLAN_FIXES['planning_transactional_repeat'].format(expected=25, used='đặt mua', action='hủy đơn',
                                                              owner='', brand='X')
    assert 'Vị trí 25' in text and '"hủy đơn"' in text


def test_distinct_transactional_actions_pass():
    from backend.domains.brand.prompt_diversity import transactional_repeat_issues
    aspects = ['Đặt mua sổ A5', 'Thanh toán đơn sổ A6', 'Hủy đơn đặt sổ chấm', 'Theo dõi đơn sổ lịch tuần',
               'Gửi yêu cầu đổi trả sổ bìa cứng', 'Đổi địa chỉ giao cho đơn sổ A5']
    assert transactional_repeat_issues([dict(intent='transactional', aspect=a) for a in aspects]) == []
