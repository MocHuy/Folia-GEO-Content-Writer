"""Offline brand knowledge synchronization, provenance and editorial context."""
import copy

from backend.agent.context_manager import compact_brand_summary
from backend.agent.evidence_policy import resolve_trust_tier
from backend.domains.knowledge.brand_knowledge import brand_source, sync_brand_knowledge
from backend.domains.knowledge.research import real_sources
from backend.domains.knowledge.source_retrieval import retrieve, snapshot
from backend.tests.brand.test_brand_domain import rich_profile
from backend.tests.brand.test_brand_profile_api import make_client, save, activate


def test_brand_knowledge_keeps_competitors_and_scope_without_web_evidence():
    brand = {'name': 'Mộc', 'description': 'Trà thảo mộc cho người pha tại nhà',
             'competitors': [{'name': 'Trà Khác', 'aliases': ['Other Tea']}],
             'personas': [{'name': 'Người thích trà'}], 'profileRef': {'id': 'moc', 'version': 1}}
    original = copy.deepcopy(brand)
    a, b = brand_source(brand, 'room-a'), brand_source(brand, 'room-b')
    assert brand == original
    assert a['id'] != b['id'] and a['snapshotId'] != b['snapshotId']
    assert a['newsroomId'] == 'room-a' and a['origin'] == 'brand-profile'
    assert a['trustTier'] == 'A' and real_sources([a]) == []
    assert 'Other Tea' in a['content'] and 'Trà Khác' in a['content']
    for chunk in a['chunks']:
        assert a['content'][chunk['start']:chunk['end']] == chunk['quote']
        assert resolve_trust_tier(chunk)[0] == 'A'
    assert retrieve([a], 'Other Tea')['sources'][0]['id'] == a['id']
    summary = compact_brand_summary(brand)
    assert summary['competitors'] == brand['competitors']
    assert summary['personas'] == brand['personas']


def test_brand_knowledge_sync_retires_synthetic_sources_and_is_idempotent():
    brand = {'name': 'Mộc', 'description': 'Trà thảo mộc'}
    external = {'id': 'external', 'origin': 'web', 'content': 'Independent source'}
    state = {'brand': brand, 'sources': [brand_source(brand), copy.deepcopy(external)]}
    assert sync_brand_knowledge(state)
    assert state['sources'] == [external]
    assert not sync_brand_knowledge(state)
    state['brand']['description'] = 'Trà thảo mộc và dụng cụ pha trà'
    assert not sync_brand_knowledge(state)
    assert state['sources'] == [external]


def test_activation_preserves_profile_versions_and_retires_legacy_evidence(tmp_path):
    app, client = make_client(tmp_path)
    independent = snapshot({'id': 'independent-tea', 'title': 'Hướng dẫn pha trà',
                            'origin': 'web', 'originalUrl': 'https://example.org/tea',
                            'domain': 'example.org', 'content': 'Tráng ấm trước khi pha trà.'})
    with app.state.store.atomic_change():
        app.state.store.state['sources'].append(independent)
    original_sources = {s['id'] for s in app.state.store.state['sources']}
    first = rich_profile()
    first_record = save(client, first)
    # Simulate an older workspace that persisted a synthetic profile source.
    with app.state.store.atomic_change():
        app.state.store.state['sources'].append(brand_source(app.state.store.state['brand']))
    assert activate(client, first).status_code == 200
    assert {s['id'] for s in app.state.store.state['sources']} == original_sources
    summary = compact_brand_summary(app.state.store.state['brand'])
    assert any(item['name'] == 'Trà Khác' and 'Other Tea' in item['aliases'] for item in summary['competitors'])
    second = copy.deepcopy(first)
    second['version'] = 2
    save(client, second)
    assert client.get('/api/brand-profiles').json()['active'] == {'id': first['id'], 'version': 1}
    assert activate(client, second).status_code == 200
    assert client.get('/api/brand-profiles/' + first['id'] + '/versions/1').json()['profile'] == first_record['profile']
    restarted, other = make_client(tmp_path)
    assert {s['id'] for s in restarted.state.store.state['sources']} == original_sources
    assert not any(s.get('origin') == 'brand-profile' for s in other.get('/api/workspace').json()['sources'])
    assert other.get('/api/brand-profiles').json()['active'] == {'id': second['id'], 'version': 2}
    # Startup also retires legacy sources, without activating a saved candidate.
    candidate = copy.deepcopy(second)
    candidate['version'] = 3
    save(other, candidate)
    with restarted.state.store.atomic_change():
        restarted.state.store.state['sources'].append(brand_source(restarted.state.store.state['brand']))
    migrated_app, migrated = make_client(tmp_path)
    assert {s['id'] for s in migrated_app.state.store.state['sources']} == original_sources
    assert not any(s.get('origin') == 'brand-profile' for s in migrated.get('/api/workspace').json()['sources'])
    assert migrated.get('/api/brand-profiles').json()['active'] == {'id': second['id'], 'version': 2}
