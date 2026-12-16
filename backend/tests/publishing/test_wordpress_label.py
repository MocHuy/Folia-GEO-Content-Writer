"""The article list shows the confirmed WordPress outcome, apart from the editorial status."""
import pytest
from fastapi.testclient import TestClient

from backend.agent.content import touch
from backend.app import create_app
from backend.storage.publication_repository import revision_data


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path / 'workspace.json', tick_seconds=100)


@pytest.fixture
def client(app):
    with TestClient(app, base_url='http://localhost') as c:
        assert c.post('/api/auth/login', json={'username': 'user', 'password': '123'}).status_code == 200
        yield c


def sent(app, key, *, action, state, status, revision=None, article_id='a1'):
    """Store one WordPress job the way the repository records it, without calling WordPress."""
    store = app.state.store
    article = next(a for a in store.state['articles'] if a['id'] == article_id)
    revision = revision or revision_data(article, store.state['brand'])['revisionId']
    repo = store.n5
    job = repo.enqueue(kind='wordpress', scope='wordpress:site', key=key, actor='tester', approved=True,
                       payload={'articleId': article_id, 'revisionId': revision, 'action': action})
    token = repo.claim(job['id'], 'tester', lease_seconds=60)['leaseToken']
    if state == 'succeeded':
        repo.finish(job['id'], token, result={'status': status, 'url': 'https://example.test/post',
                                              'remoteId': '12'})
    else:
        repo.finish(job['id'], token, state=state, error='fixture')
    return job


def label(client, article_id='a1'):
    article = next(a for a in client.get('/api/workspace').json()['articles'] if a['id'] == article_id)
    return article.get('wordpressPublication')


def test_no_label_without_a_publish_job(client, app):
    assert label(client) is None
    sent(app, 'draft', action='draft', state='succeeded', status='draft')
    assert label(client) is None


def test_failed_or_unclear_publish_job_has_no_label(client, app):
    sent(app, 'failed', action='publish', state='failed', status='publish')
    assert label(client) is None


def test_confirmed_publish_marks_the_matching_revision(client, app):
    before = next(a for a in client.get('/api/workspace').json()['articles'] if a['id'] == 'a1')['status']
    job = sent(app, 'publish', action='publish', state='succeeded', status='publish')
    assert label(client) == {'current': True, 'url': 'https://example.test/post', 'remoteId': '12',
                             'jobId': job['id']}
    # Editorial status stays what it was.
    after = next(a for a in client.get('/api/workspace').json()['articles'] if a['id'] == 'a1')['status']
    assert after == before


def test_edit_after_publish_keeps_label_but_marks_it_previous(client, app):
    sent(app, 'publish', action='publish', state='succeeded', status='publish')
    article = next(a for a in app.state.store.state['articles'] if a['id'] == 'a1')
    article['title'] = 'Tiêu đề đã sửa sau khi đăng'
    touch(article)
    app.state.store.save()
    published = label(client)
    assert published and published['current'] is False and published['url'] == 'https://example.test/post'


def test_confirmed_trash_after_publish_removes_the_label(client, app):
    sent(app, 'publish', action='publish', state='succeeded', status='publish')
    sent(app, 'delete', action='delete', state='succeeded', status='trash')
    assert label(client) is None
