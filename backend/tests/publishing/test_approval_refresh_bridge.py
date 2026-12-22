"""Approval to UC08 and WordPress gates, with fixture model/CMS only."""
import copy
import pytest

from backend.agent.content import approval_current, touch
from backend.storage.workspace import Store
from backend.tests.authoring.test_ai_refresh import RefreshStub
from backend.tests.publishing.test_n5_publication import (
    prepare, approve_content, login, ok, proposal, confirm,
)


def test_n5_approval_opens_uc08_and_refresh_still_requires_review(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    article = app.state.store.state['articles'][0]
    assert article['status'] == 'published' and approval_current(article)
    assert remote.writes == 0  # Content approval never publishes a post.
    persisted = Store(tmp_path / 'workspace.sqlite3').state['articles'][0]
    assert persisted['status'] == 'published' and approval_current(persisted)

    app.state.api_handlers.articles.ai_client = RefreshStub()
    login(client, 'writer')
    before = ok(client.get('/api/articles/a1'))
    result = ok(client.post('/api/articles/a1/refresh', json={
        'mode': 'ai', 'scope': 'selected', 'locations': ['content.0.paragraphs.0'],
        'instruction': 'Cập nhật cách diễn đạt theo nguồn.',
        'contentHash': before['contentHash'], 'contentVersion': before['contentVersion'],
    }))
    candidate = result['refreshProposal']
    assert candidate['status'] == 'pending'
    assert ok(client.get('/api/articles/a1'))['content'] == before['content']
    login(client, 'reviewer')
    after = ok(client.post('/api/articles/a1/refresh-approve', json={'proposalId': candidate['id']}))
    assert after['status'] == 'review'
    assert not after.get('approvalCurrent') and not after.get('n5ApprovalId')
    assert after['versions'][-1]['content'] == before['content']
    assert proposal(client, app.state.n5.current(article), request_id='after-refresh-blocked').status_code == 409
    assert remote.writes == 0


@pytest.mark.parametrize('endpoint', ['submission', 'publication-state'])
def test_current_legacy_n5_approval_is_repaired_once(tmp_path, endpoint):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    article = app.state.store.state['articles'][0]
    article.update(status='review', approval=None, approvedAt=None)
    app.state.store.save()
    state = ok(client.get('/api/articles/a1/' + endpoint))
    assert state.get('submission', state)['contentApproved']
    assert article['status'] == 'published' and approval_current(article)
    approval = copy.deepcopy(article['approval'])
    ok(client.get('/api/articles/a1/' + endpoint))
    assert article['approval'] == approval and remote.writes == 0


def test_changed_legacy_approval_cannot_open_uc08(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    article = app.state.store.state['articles'][0]
    article['title'] += ' changed'
    touch(article)
    article['status'] = 'review'
    app.state.store.save()
    assert not ok(client.get('/api/articles/a1/submission'))['contentApproved']
    assert article['status'] == 'review' and not approval_current(article)
    assert remote.writes == 0


def test_confirmed_wordpress_job_rechecks_approval_before_execution(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    ok(confirm(client, job))
    article = app.state.store.state['articles'][0]
    article['title'] += ' edited after confirmation'
    touch(article)
    app.state.store.save()
    login(client, 'reviewer')
    response = client.post('/api/publication-jobs/' + job['id'] + '/execute', json={})
    assert response.status_code == 409
    assert remote.writes == 0


def test_resubmission_and_rejection_clear_local_approval(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    article = app.state.store.state['articles'][0]
    login(client, 'writer')
    submission = ok(client.post('/api/articles/a1/submit', json={'revisionId': revision}))
    assert article['status'] == 'review' and not approval_current(article)
    login(client, 'reviewer')
    ok(client.post('/api/articles/a1/decide', json={
        'revisionId': revision, 'submissionId': submission['submissionId'],
        'decision': 'reject', 'reason': 'Cần chỉnh sửa nội dung trước khi duyệt lại.',
    }))
    assert article['status'] == 'rejected' and not approval_current(article)
    assert remote.writes == 0
