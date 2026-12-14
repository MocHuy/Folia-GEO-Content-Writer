import copy

import pytest

from backend.agent.content import touch
from backend.core.fixtures import TEMPLATE
from backend.domains.editorial.revisions import has_complete_body, is_completed_draft
from backend.api.publishing import N5API
from backend.storage.workspace import Store


def body(text='Nội dung hoàn chỉnh.'):
    return [
        {'id': 'main', 'heading': 'Nội dung', 'paragraphs': [text]},
        {'id': 'faq-1', 'heading': 'Câu hỏi?', 'paragraphs': ['Câu trả lời.']},
    ]


def test_completed_versions_wait_for_final_stage_and_survive_rewrites_and_restart(tmp_path):
    state = copy.deepcopy(TEMPLATE)
    article = copy.deepcopy(state['articles'][0])
    article.update(id='completed-history', content=[], excerpt='', status='draft', stageIndex=-1,
                   contentVersion=0, outline=None, versions=[])
    state['articles'] = [article]
    store = Store(tmp_path / 'history.sqlite3', initial_state=state)
    article = store.state['articles'][0]
    api = N5API(store, None)

    def items():
        return api.dispatch('articles/completed-history/revisions', 'GET', {}, None)['items']

    def save(**changes):
        article.update(changes)
        touch(article)
        store.save()

    assert items() == []
    save(status='writing', stageIndex=0, outline={
        'sections': [{'id': 'main'}], 'faq': [{'question': 'Câu hỏi?'}],
    })
    assert items() == []
    save(content=body()[:1], status='review', stageIndex=3)
    assert items() == []  # Even a final status cannot promote a partial draft.
    save(content=body(), status='checking', stageIndex=1)
    assert items() == []
    save(status='review', stageIndex=3)
    first = items()
    assert len(first) == 1 and first[0]['versionNumber'] == 1
    assert first[0]['contentVersion'] > 1
    original_id = first[0]['revisionId']

    save(status='writing', stageIndex=0)
    save(content=body('Bản mới đang viết.')[:1])
    assert [item['revisionId'] for item in items()] == [original_id]
    save(status='failed', stageIndex=0)
    assert len(items()) == 1
    save(content=body('Bản mới hoàn chỉnh.'), status='checking', stageIndex=2)
    assert len(items()) == 1
    save(status='review', stageIndex=3)
    assert [item['versionNumber'] for item in items()] == [1, 2]

    # Captures remain immutable for approval/audit, including internal checkpoints.
    assert len(store.n5.revisions(article['id'])) > len(items())
    store.state['brand']['tagline'] = 'Hồ sơ cập nhật, nội dung không đổi'
    store.save()
    assert [item['versionNumber'] for item in items()] == [1, 2]
    reopened = Store(store.path)
    restored_api = N5API(reopened, None)
    assert [item['versionNumber'] for item in restored_api.dispatch(
        'articles/completed-history/revisions', 'GET', {}, None)['items']] == [1, 2]


@pytest.mark.parametrize('content', [[], [{'heading': 'Chỉ có tiêu đề'}],
    [{'heading': 'Trống', 'paragraphs': ['  ']}]])
def test_excerpt_or_headings_are_not_completed_body(content):
    assert not has_complete_body({'content': content, 'excerpt': 'Đã có lời mở đầu.'})


@pytest.mark.parametrize('status,stage', [('draft', -1), ('researching', -1), ('writing', 0),
    ('checking', 1), ('checking', 2), ('failed', 3), ('paused_by_budget', 1), ('review', 1)])
def test_inflight_or_failed_drafts_cannot_be_promoted(status, stage):
    assert not is_completed_draft({'content': body(), 'status': status, 'stageIndex': stage})


def test_finished_list_and_table_drafts_are_supported_without_a_provider():
    assert is_completed_draft({'status': 'review', 'content': [
        {'heading': 'Danh sách', 'list': ['Một mục']},
        {'heading': 'Bảng', 'table': [['Một ô']]},
    ]})
