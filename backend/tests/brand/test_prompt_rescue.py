"""Offline tests for the last step of B03: options for the few questions that still fail."""
import copy
import json

import pytest

from backend.domains.brand.prompt_generation import PromptGenerationError, generate_prompts
from backend.domains.brand.prompt_rescue import MAX_ROWS, OPTIONS, ROUNDS
from backend.domains.brand.prompt_review import CRITERIA
from backend.tools.demos.prompt_generation_demo import TOPICS, demo_brand
from backend.tests.brand.test_generation_targeted_repairs import setup_case
from backend.tests.brand.test_prompt_diversity import IntentStub

BAD = 'Ghi thế nào cho dễ phết lại lần {}?'
GOOD = 'Làm sao ghi chú để dễ đọc lại sau buổi học?'


class Rescue(IntentStub):
    """Quality review fails any text with "phết"; the rescue call returns the given options."""

    def __init__(self, *outputs, labels, options, slots=1):
        super().__init__(*outputs, labels=labels)
        self.options, self.slots, self.rescue, self.reviewed = options, slots, [], []

    def json(self, **kwargs):
        if kwargs['name'] == 'brand_prompt_rescue':
            self.rescue.append(json.loads(kwargs['user']))
            return dict(data=dict(rows=[dict(options=[dict(text=text, keywords=['ghi chú']) for text in self.options])
                                        for _ in range(self.slots)]))
        if kwargs['name'] == 'prompt_quality_review':
            rows = json.loads(kwargs['user'])['candidates']
            self.reviewed.append([row['text'] for row in rows])
            judgments = [dict(id=row['id'], observed_intent=row['intent'], **{key: 'pass' for key in CRITERIA})
                         for row in rows]
            for row, judgment in zip(rows, judgments):
                if 'phết' in row['text']:
                    judgment.update(natural_clear='fail', reason='Từ sai.')
            return dict(data=dict(judgments=judgments))
        return super().json(**kwargs)


def case(options, failing=1, labels_extra=()):
    value, groups, labels = setup_case()
    candidate = copy.deepcopy({key: value[key] for key in ('brand_profile', 'topics', 'prompts')})
    texts = [[BAD.format(f'{turn} {n}') for n in range(failing)] for turn in ('một', 'hai', 'ba')]
    for n in range(failing):
        candidate['prompts'][n]['text'] = texts[0][n]
    repairs = [dict(replacements=[dict(text=text, keywords=['ghi chú']) for text in turn]) for turn in texts[1:]]
    labels.update({text: 'informational' for turn in texts for text in turn})
    labels.update({text: 'informational' for text in options})
    labels.update(dict(labels_extra))
    return Rescue(dict(groups=groups), candidate, *repairs, labels=labels, options=options, slots=failing)


def run(client, **kwargs):
    return generate_prompts(demo_brand(), TOPICS, client, plan_with_model=True, review_quality=True, **kwargs)


def test_last_failing_question_is_replaced_by_the_first_option_that_passes_every_check():
    # Runs 12/12/2026 echo: 29 good questions were lost because one kept failing.
    off_intent = 'Nên mua loại sổ nào để ghi chú mỗi ngày?'
    options = ['Ghi chú thật gọn sau mỗi buổi học', off_intent, 'Ghi thế nào cho khỏi phết mực?', GOOD]
    client = case(options, labels_extra={off_intent: 'commercial'})
    result = run(client)
    assert result['report']['passed'] and result['repairs'] == 2
    assert result['prompt_set']['prompts'][0]['text'] == GOOD and len(result['prompt_set']['prompts']) == 30
    event = next(row for row in result['trace'] if row['event'] == 'rescue')
    assert event['positions'] == [1] and event['chosen'] == [dict(position=1, text=GOOD)]
    assert {code for row in event['rejected'] for code in row['codes']} == {
        'not_a_question', 'intent_semantic_mismatch', 'prompt_quality_mismatch'}
    # Options of one slot are judged one at a time, never in one batch.
    assert client.reviewed[-2:] == [[options[2]], [GOOD]]
    review = result['quality_review']
    assert review['status'] == 'accepted' and len(review['judgments']) == 30
    assert review['rescued_ids'] == [result['prompt_set']['prompts'][0]['id']]
    target = client.rescue[0]['targets'][0]
    assert target['rejected'][-1]['failed_checks'] == ['prompt_quality_mismatch'] and len(target['rejected']) == 3
    assert target['rejected'][-1]['reason'] == 'Từ sai.' and len(client.rescue) == 1


def test_set_still_fails_when_no_option_passes():
    client = case(['Ghi thế nào cho khỏi phết mực?', 'Ghi sao cho mực không phết?', 'Vì sao mực hay phết ra?',
                   'Ghi chú sao cho đừng phết?'])
    with pytest.raises(PromptGenerationError) as failure:
        run(client)
    output = failure.value.as_dict()
    assert failure.value.code == 'invalid_output' and not output['report']['passed']
    # The stored candidate is the one the last repair produced, not a rejected option.
    assert output['candidate_prompt_set']['prompts'][0]['text'] == BAD.format('ba 0')
    assert len(client.rescue) == ROUNDS and len(client.reviewed) == 3 + OPTIONS


def test_option_that_repeats_a_rejected_or_kept_question_or_names_the_brand_is_refused():
    value, _, _ = setup_case()
    kept = value['prompts'][5]['text']
    client = case([BAD.format('một 0'), kept, 'Mộc Trà ghi chú thế nào?', BAD.format('hai 0')])
    with pytest.raises(PromptGenerationError) as failure:
        run(client)
    event = next(row for row in failure.value.trace if row['event'] == 'rescue')
    codes = [row['codes'] for row in event['rejected']]
    assert 'repeated_rejected_text' in codes[0] and 'duplicate_text' in codes[1]
    assert 'brand_outside_navigational' in codes[2] and 'repeated_rejected_text' in codes[3]
    assert len(client.reviewed) == 3


def test_rescue_is_not_used_for_too_many_questions_or_without_repairs():
    client = case([GOOD] * 4, failing=MAX_ROWS + 1)
    with pytest.raises(PromptGenerationError):
        run(client)
    assert client.rescue == []
    client = case([GOOD] * 4)
    with pytest.raises(PromptGenerationError):
        run(client, max_repairs=0)
    assert client.rescue == []


def test_two_slots_never_take_the_same_option():
    second = 'Ghi chú theo màu có giúp nhớ bài lâu hơn không?'
    client = case([GOOD, second, 'Nên chừa lề bao nhiêu khi ghi chú?', 'Ghi chú bằng sơ đồ bắt đầu từ đâu?'], failing=2)
    result = run(client)
    assert [row['text'] for row in result['prompt_set']['prompts'][:2]] == [GOOD, second]


def test_unreadable_rescue_reply_fails_the_set_as_before():
    client = case(['x'])
    with pytest.raises(PromptGenerationError) as failure:
        run(client)
    assert failure.value.code == 'invalid_output'
    assert next(row for row in failure.value.trace if row['event'] == 'rescue')['error'] == 'invalid_output'


def test_second_round_gets_the_options_the_first_one_lost():
    client = case(['Ghi thế nào cho khỏi phết mực?', 'Ghi sao cho mực không phết?', 'Vì sao mực hay phết ra?',
                   'Ghi chú sao cho đừng phết?'])
    original = client.json

    def json_with_better_second_round(**kwargs):
        if kwargs['name'] == 'brand_prompt_rescue' and client.rescue:
            client.options = [GOOD] * OPTIONS
        return original(**kwargs)

    client.labels[GOOD] = 'informational'
    client.json = json_with_better_second_round
    result = run(client)
    assert result['prompt_set']['prompts'][0]['text'] == GOOD
    second = client.rescue[1]['targets'][0]['rejected']
    assert 'Vì sao mực hay phết ra?' in [row['text'] for row in second] and second[-1]['reason'] == 'Từ sai.'


@pytest.mark.parametrize('better', [True, False])
def test_question_read_differently_the_second_time_is_swapped_or_kept(better):
    # Runs rescue-r3, plan-r1 and plan-r2: the set passed, then the next reader saw another intent.
    client = case([GOOD] * OPTIONS if better else ['Không phải câu hỏi'] * OPTIONS, failing=0)
    client.slots = 1
    client.labels[GOOD] = 'informational'
    original, reads = client.json, []

    def json_with_wavering_reader(**kwargs):
        response = original(**kwargs)
        if kwargs['name'] == 'prompt_intent_review' and 'text' in json.loads(kwargs['user'])['items'][0]:
            reads.append(1)
            if len(reads) == 2:
                response['data']['judgments'][0]['observed_intent'] = 'commercial'
        return response

    client.json = json_with_wavering_reader
    before = setup_case()[0]['prompts'][0]['text']
    result = run(client)
    assert result['report']['passed'] and result['prompt_set']['prompts'][0]['text'] == (GOOD if better else before)
    assert next(t for t in result['trace'] if t['event'] == 'borderline_intents')['positions'] == [1]
