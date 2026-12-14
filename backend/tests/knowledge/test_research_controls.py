"""Offline coverage for stopping research and publishing selected evidence early."""
import copy

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.api.views import article_view
from backend.tools.demos.n4_demo import FixtureClient, run_demo


def setup_article(tmp_path):
    app = create_app(tmp_path / 'controls.sqlite3', FixtureClient(), tick_seconds=100)
    article = run_demo()
    article.update(engine='ai', status='researching', stageIndex=-1,
                   researchCheckpoint={'queries': ['Saved question'], 'searches': {}},
                   researchMode='web')
    app.state.store.state['articles'].append(article)
    app.state.store.save()
    client = TestClient(app, base_url='http://localhost')
    client.post('/api/auth/login', json={'username': 'user', 'password': '123'})
    return app, article, client


def test_stop_then_resume_and_restart_research(tmp_path):
    app, article, client = setup_article(tmp_path)
    endpoint = f"/api/articles/{article['id']}/run"
    checkpoint = copy.deepcopy(article['researchCheckpoint'])
    assert client.post(endpoint, json={'stopResearch': True}).json()['status'] == 'failed'
    assert article['lastFailure']['code'] == 'user_stopped'
    assert article['researchCheckpoint'] == checkpoint
    assert client.post(endpoint, json={'resumeStage': True}).json()['status'] == 'researching'
    assert article['researchCheckpoint'] == checkpoint
    assert client.post(endpoint, json={'resumeStage': True}).status_code == 409
    article.update(status='failed', budgetStage='research')
    article['researchCheckpoint']['discovery'] = {'saved': True}
    article['researchCheckpoint']['searches'] = {'old': {}}
    response = client.post(endpoint, json={'restartStage': True})
    assert response.status_code == 200, response.text
    assert article['researchCheckpoint'] == {'discovery': {'saved': True}}


def test_running_stop_waits_for_observer_and_preserves_checkpoint(tmp_path, monkeypatch):
    app, article, client = setup_article(tmp_path)
    endpoint = f"/api/articles/{article['id']}/run"

    def advance(candidate, state, ai_client, research_client, *, observe, **kwargs):
        candidate['researchCheckpoint']['searches']['finished'] = {'sources': []}
        before = copy.deepcopy(article)
        response = client.post(endpoint, json={'stopResearch': True})
        assert response.status_code == 200
        assert response.json()['activeActivity']['stopRequested'] is True
        assert article == before
        observe({'node': 'web-search', 'message': 'Next safe boundary'})
        raise AssertionError('Work continued after stop request')

    monkeypatch.setattr('backend.core.runtime.advance', advance)
    app.state.tick()
    assert article['status'] == 'failed'
    assert article['lastFailure']['code'] == 'user_stopped'
    assert 'finished' in article['researchCheckpoint']['searches']
    assert article['id'] not in app.state.store.live_activity


def test_live_evidence_view_does_not_mutate_persisted_article(tmp_path):
    _, article, _ = setup_article(tmp_path)
    before = copy.deepcopy(article)
    selected = [{'id': 'selected', 'title': 'Selected article', 'chunks': []}]
    view = article_view(article, {'researchSnapshot': {
        'evidenceSources': selected, 'sourceIds': ['selected'], 'status': 'published'}})
    assert view['evidenceSources'] == selected
    assert view['sourceIds'] == ['selected']
    assert view['status'] == 'researching'
    assert article == before


def test_stop_and_resume_works_during_writing_and_checking(tmp_path):
    app, article, client = setup_article(tmp_path)
    endpoint = f"/api/articles/{article['id']}/run"
    # Stop during writing stage (stageIndex=0)
    article.update(status='writing', stageIndex=0)
    app.state.store.save()
    stopped = client.post(endpoint, json={'stop': True})
    assert stopped.status_code == 200
    assert stopped.json()['status'] == 'failed'
    assert article['lastFailure'] == {'stage': 'writer', 'code': 'user_stopped'}
    resumed = client.post(endpoint, json={'resumeStage': True})
    assert resumed.status_code == 200
    assert resumed.json()['status'] == 'writing'

    # Stop during checking stage (stageIndex=1)
    article.update(status='checking', stageIndex=1)
    app.state.store.save()
    stopped_check = client.post(endpoint, json={'stop': True})
    assert stopped_check.status_code == 200
    assert article['lastFailure'] == {'stage': 'fact-check', 'code': 'user_stopped'}
    resumed_check = client.post(endpoint, json={'resumeStage': True})
    assert resumed_check.status_code == 200
    assert resumed_check.json()['status'] == 'checking'

