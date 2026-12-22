"""CMS writes require an actual owner/reviewer, even with legacy canPublish grants."""
import pytest

from backend.api.errors import ApiError
from backend.security.auth import authorize, can_publish_wordpress
from backend.tests.publishing.test_n5_publication import prepare, approve_content, proposal, confirm, login, ok


@pytest.mark.parametrize('role', ['writer', 'admin', 'editor_in_chief'])
@pytest.mark.parametrize('action', ['confirm', 'execute', 'cancel', 'reconcile'])
def test_publish_flag_cannot_override_role(role, action):
    user = {'username': 'fixture', 'role': 'owner' if role == 'editor_in_chief' else role,
            'newsroomRole': role, 'newsroomId': 'fixture-room', 'canPublish': True}
    assert not can_publish_wordpress(user)
    with pytest.raises(ApiError) as error:
        authorize(user, f'publication-jobs/job/{action}', 'POST')
    assert error.value.status == 403


@pytest.mark.parametrize('role', ['owner', 'reviewer'])
def test_owner_and_authorized_reviewer_can_publish(role):
    user = {'username': 'fixture', 'role': role, 'newsroomRole': role,
            'newsroomId': 'fixture-room', 'canPublish': True}
    assert can_publish_wordpress(user)
    authorize(user, 'publication-jobs/job/execute', 'POST')


def test_writer_cannot_execute_even_after_reviewer_confirms(tmp_path):
    app, client, remote, revision = prepare(tmp_path)
    approve_content(client, revision)
    job = ok(proposal(client, revision))
    ok(confirm(client, job))
    login(client, 'writer')
    assert client.post('/api/publication-jobs/' + job['id'] + '/execute').status_code == 403
    assert remote.writes == 0
    with pytest.raises(ApiError):
        app.state.n5.execute(job, {'username': 'user', 'role': 'writer', 'canPublish': True})
    assert remote.writes == 0
    login(client, 'reviewer')
    assert ok(client.post('/api/publication-jobs/' + job['id'] + '/execute'))['state'] == 'succeeded'
    assert remote.writes == 1
