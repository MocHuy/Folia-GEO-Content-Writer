"""The web B04 settles a stopped set by itself only when every open pair is one answer."""
import copy
import pytest
from backend.domains.brand.prompt_conflict_repair import auto_drop_ready
from backend.tests.brand.test_semantic_dedup import prompt_set


def waiting(rows, decisions, review_status='reviewed'):
    """A B04 result stopped at pair review, shaped like deduplicate_prompt_set's."""
    return dict(status='needs_review', prompt_set=None, candidate_prompts=copy.deepcopy(rows),
                report=dict(issues=[dict(code='semantic_pairs_need_review', path='/prompts')],
                            pair_reviews=[dict(status=review_status)],
                            final_pairs=dict(semantic_decisions=decisions)))


def pair(rows, left, right, verdict='same_answer', similarity=0.84):
    return dict(left_id=rows[left]['id'], right_id=rows[right]['id'], verdict=verdict,
                similarity=similarity, reason=f'Fixture {verdict}')


def test_same_answer_pairs_of_a_finished_review_are_ready():
    rows = prompt_set()['prompts']
    ready = auto_drop_ready(waiting(rows, [pair(rows, 1, 0), pair(rows, 2, 3, 'different_answers')]))
    assert [(p['left_id'], p['right_id']) for p in ready] == [(rows[1]['id'], rows[0]['id'])]


@pytest.mark.parametrize('decisions,review_status', [
    (lambda rows: [pair(rows, 0, 1), pair(rows, 2, 3, 'uncertain')], 'reviewed'),
    (lambda rows: [pair(rows, 0, 1)], 'failed'),
])
def test_uncertain_pairs_or_an_incomplete_review_still_wait_for_a_person(decisions, review_status):
    rows = prompt_set()['prompts']
    assert auto_drop_ready(waiting(rows, decisions(rows), review_status)) == []


def test_a_set_that_passed_or_stopped_for_another_reason_is_not_touched():
    rows = prompt_set()['prompts']
    passed = dict(waiting(rows, [pair(rows, 0, 1)]), status='passed')
    other = waiting(rows, [pair(rows, 0, 1)])
    other['report']['issues'] = [dict(code='too_few_prompts', path='/prompts')]
    assert auto_drop_ready(passed) == [] and auto_drop_ready(other) == []
