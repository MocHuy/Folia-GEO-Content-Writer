"""N2/N5 API integration with independent workspace/clients. Zero external calls."""
import copy
import hashlib
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.brand_brief_demo import DEMO_BRIEF, DemoBriefClient, demo_candidate
from backend.contracts.brand_visibility import validate_contract
from backend.n5_repository import encode

ROOT = Path(__file__).resolve().parents[2]


def complete_profile(version=1):
    value = json.loads((ROOT / 'contracts/n2-b01/examples/valid/BrandProfile.json').read_text(encoding='utf-8'))
    attrs = {'description': 'Thương hiệu thử nghiệm phục vụ đồ án của nhóm.',
             'audience': 'Người pha trà tại nhà.', 'voice': 'Gần gũi, rõ ràng và cụ thể.'}
    source = {'id': 'clarification-1', 'kind': 'clarification', 'reference': 'fixture:details', 'text': '\n'.join(attrs.values())}
    value['sources'].append(source)
    value['attributes'].update(attrs)
    for key, quote in attrs.items():
        start = source['text'].index(quote)
        value['provenance'].append({'path': '/attributes/' + key, 'source_id': source['id'],
                                    'quote': quote, 'start': start, 'end': start + len(quote)})
    value['missing_info'] = [k for k in value['missing_info'] if k not in attrs]
    value['clarification_questions'] = [q for q in value['clarification_questions'] if q['field'] not in attrs]
    value['version'] = version
    validate_contract('BrandProfile', value)
    return value


def login(client, role='admin'):
    assert client.post('/api/auth/login', json={'username': {'writer': 'user', 'reviewer': 'user2'}.get(role, role), 'password': '123'}).status_code == 200


def make_client(tmp_path, brief_client=None):
    app = create_app(tmp_path / 'workspace.sqlite3', brief_client=brief_client)
    client = TestClient(app, base_url='http://localhost')
    login(client)
    return app, client


def save(client, document):
    response = client.post('/api/brand-profiles', json={'profile': document, 'expectedVersion': document['version'] - 1})
    assert response.status_code == 200, response.text
    return response.json()


def path(document):
    return f"/api/brand-profiles/{document['id']}/versions/{document['version']}"


def activate(client, document):
    preview = client.get(path(document) + '/preview')
    assert preview.status_code == 200, preview.text
    return client.post(path(document) + '/activate', json={'confirm': True, 'expectedBrandHash': preview.json()['baseBrandHash']})


def test_profile_snapshot_versions_provenance_restart_and_immutability(tmp_path):
    app, client = make_client(tmp_path)
    first = complete_profile()
    old_sources = copy.deepcopy(app.state.store.state['sources'])
    record = save(client, first)
    assert record['profile'] == first and record['submittedProfile'] == first
    second = complete_profile(2)
    save(client, second)
    assert client.post('/api/brand-profiles', json={'profile': second, 'expectedVersion': 1}).status_code == 409
    assert client.get('/api/brand-profiles').json()['active'] is None
    assert app.state.store.state['brand']['name'] == 'Hiên Trà'
    # Explicitly activate version one even though version two has been saved.
    assert activate(client, first).status_code == 200
    restarted, other = make_client(tmp_path)
    loaded = other.get(path(first)).json()
    assert loaded['profile'] == first
    assert loaded['profileHash'] == hashlib.sha256(encode(first).encode('utf-8')).hexdigest()
    assert other.get('/api/brand-profiles').json()['active'] == {'id': first['id'], 'version': 1}
    assert restarted.state.store.state['sources'] == old_sources
    with pytest.raises(sqlite3.IntegrityError), restarted.state.store.connect() as db:
        db.execute('UPDATE n5_brand_profiles SET data=?', ('{}',))
    assert other.get('/api/admin/users').status_code == 200


def test_activation_invalidates_artifacts_without_inheriting_fixture_facts(tmp_path):
    app, client = make_client(tmp_path)
    store = app.state.store
    store.state['brand']['approvedClaims'] = [{'claim': 'Old approved claim', 'evidenceId': 'old'}]
    store.state['brand']['schemaProfile'] = {'author': {'@type': 'Person', 'name': 'Old author'}}
    for article in store.state['articles']:
        article.update(editorReview={'id': 'old-editor'}, schemaResult={'valid': True}, n5ApprovalId='old-decision')
    store.save()
    document = complete_profile()
    save(client, document)
    response = activate(client, document)
    assert response.status_code == 200, response.text
    brand = response.json()['brand']
    assert brand['name'] == document['attributes']['name']
    assert brand['products'] == [] and brand['approvedClaims'] == [] and 'schemaProfile' not in brand
    assert brand['profileMissingInfo'] == document['missing_info']
    for article in store.state['articles']:
        assert article.get('verification') is None and article.get('approval') is None
        assert 'editorReview' not in article and 'schemaResult' not in article and 'n5ApprovalId' not in article
    assert client.put('/api/brand', json=brand).status_code == 409
    assert any(a['action'] == 'brand-profile-activate' and a['actor'] == 'admin' for a in store.n5.audits())


def test_partial_analysis_persists_candidate_but_never_activates(tmp_path):
    app, client = make_client(tmp_path, DemoBriefClient())
    before = copy.deepcopy(app.state.store.state['brand'])
    result = client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF})
    assert result.status_code == 200, result.text
    value = result.json()
    assert value['origin'] == 'fixture' and value['activated'] is False
    assert value['profile']['attributes']['claims'][0]['status'] == 'unverified'
    assert app.state.store.state['brand'] == before
    preview = client.get(path(value['profile']) + '/preview').json()
    assert not preview['canActivate'] and preview['blockers']
    assert activate(client, value['profile']).status_code == 409


@pytest.mark.parametrize('role', ['writer', 'reviewer'])
def test_permissions_and_missing_provider_do_not_fallback(tmp_path, role):
    app, client = make_client(tmp_path)
    assert client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF}).status_code == 503
    login(client, role)
    assert client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF}).status_code == 403
    assert client.post('/api/brand-profiles', json={'profile': complete_profile(), 'expectedVersion': 0}).status_code == 403
    assert client.get('/api/brand-profiles').json()['items'] == []
    assert client.post('/api/articles/a1/editor-review', json={'score': 100}).status_code == 403


def test_reject_bad_provenance_and_stale_activation(tmp_path):
    app, client = make_client(tmp_path)
    document = complete_profile()
    bad = copy.deepcopy(document)
    bad['provenance'][0]['quote'] = 'Fabricated quote'
    assert client.post('/api/brand-profiles', json={'profile': bad, 'expectedVersion': 0}).status_code == 400
    save(client, document)
    preview = client.get(path(document) + '/preview').json()
    app.state.store.state['brand']['tagline'] += ' changed'
    app.state.store.save()
    assert client.post(path(document) + '/activate', json={'confirm': True, 'expectedBrandHash': preview['baseBrandHash']}).status_code == 409
    assert app.state.store.state.get('brandProfileRef') is None
    assert client.post(path(document) + '/activate', json={'confirm': False, 'expectedBrandHash': preview['baseBrandHash']}).status_code == 400


def test_claim_status_cannot_be_promoted_by_http_import(tmp_path):
    app, client = make_client(tmp_path)
    document = complete_profile()
    quote = 'Sản phẩm có chất lượng được người dùng tự khai.'
    document['sources'].append({'id': 'claims', 'kind': 'brief', 'reference': 'user:claim', 'text': quote})
    document['attributes']['claims'] = [{'text': quote, 'status': 'supported', 'evidence_refs': ['unverified-ref']}]
    document['provenance'].append({'path': '/attributes/claims/0/text', 'source_id': 'claims', 'quote': quote, 'start': 0, 'end': len(quote)})
    record = save(client, document)
    assert record['profile']['attributes']['claims'][0]['status'] == 'unverified'
    assert record['submittedProfile']['attributes']['claims'][0]['status'] == 'supported'
    assert activate(client, document).json()['brand']['approvedClaims'] == []


def test_activation_rollback_restores_workspace_and_audit(tmp_path, monkeypatch):
    app, client = make_client(tmp_path)
    document = complete_profile()
    save(client, document)
    original = copy.deepcopy(app.state.store.state)
    generation = app.state.store.generation
    audit_count = len(app.state.store.n5.audits())
    def fail(db):
        raise RuntimeError('Simulated disk/transaction failure')
    monkeypatch.setattr(app.state.store, '_write_state', fail)
    # TestClient intentionally re-raises unexpected server exceptions.
    with pytest.raises(RuntimeError):
        activate(client, document)
    assert app.state.store.state == original and app.state.store.generation == generation
    assert len(app.state.store.n5.audits()) == audit_count


def test_analysis_does_not_hold_workspace_lock_or_overwrite_newer_profile(tmp_path):
    started, released = threading.Event(), threading.Event()
    class Slow:
        origin = 'fixture'
        def json(self, **kwargs):
            started.set()
            assert released.wait(10)
            return {'data': demo_candidate(), 'usage': {}}
    app, client = make_client(tmp_path, Slow())
    first = complete_profile()
    save(client, first)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, '/api/brand-profiles/analyze', json={
            'brief': DEMO_BRIEF, 'profileId': first['id'], 'expectedVersion': 1})
        assert started.wait(10)
        other = TestClient(app, base_url='http://localhost')
        login(other)
        assert other.get('/api/workspace').status_code == 200
        second = complete_profile(2)
        save(other, second)
        released.set()
        assert future.result().status_code == 409
    assert client.get(path(second)).json()['profile'] == second


def test_api_errors_safely_preserve_limits_and_b02_failures(tmp_path):
    class Broken:
        def json(self, **kwargs):
            raise RuntimeError('sensitive-client-secret')
    app, client = make_client(tmp_path, Broken())
    result = client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF})
    assert result.status_code == 502 and 'sensitive-client-secret' not in result.text
    assert client.post('/api/brand-profiles/analyze', json={'brief': ''}).status_code == 400
    assert client.post('/api/brand-profiles/analyze', json={'brief': DEMO_BRIEF, 'activate': True}).status_code == 400
    assert client.post('/api/brand-profiles/analyze', content='x' * 65537).status_code == 413
    assert client.get('/api/brand-profiles').json()['items'] == []
