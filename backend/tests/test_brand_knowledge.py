"""Offline brand knowledge synchronization, provenance and editorial context."""
import copy

from backend.agent.context_manager import compact_brand_summary
from backend.agent.evidence_policy import resolve_trust_tier
from backend.domains.knowledge.brand_knowledge import brand_source, sync_brand_knowledge
from backend.domains.knowledge.research import real_sources
from backend.domains.knowledge.source_retrieval import retrieve
from backend.tests.test_brand_domain import rich_profile
from backend.tests.test_brand_profile_api import make_client, save, activate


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


def test_brand_knowledge_sync_is_idempotent_and_replaces_active_pointer():
    state = {'brand': {'name': 'Mộc', 'description': 'Trà thảo mộc'}, 'sources': []}
    assert sync_brand_knowledge(state)
    previous = copy.deepcopy(state['sources'][0])
    assert not sync_brand_knowledge(state)
    assert state['sources'][0] == previous
    state['brand']['description'] = 'Trà thảo mộc và dụng cụ pha trà'
    assert sync_brand_knowledge(state)
    assert len(state['sources']) == 1
    assert state['sources'][0]['snapshotId'] != previous['snapshotId']


def test_activation_persists_brand_knowledge_and_keeps_previous_snapshot(tmp_path):
    app, client = make_client(tmp_path)
    first = rich_profile()
    save(client, first)
    assert not any(s['origin'] == 'brand-profile' for s in app.state.store.state['sources'])
    assert activate(client, first).status_code == 200
    current = next(s for s in app.state.store.state['sources'] if s['origin'] == 'brand-profile')
    assert current['trustTier'] == 'A'
    previous_id, previous_content = current['snapshotId'], current['content']
    assert 'Other Tea' in current['content']
    second = copy.deepcopy(first)
    second['version'] = 2
    save(client, second)
    assert next(s for s in app.state.store.state['sources'] if s['origin'] == 'brand-profile')['snapshotId'] == previous_id
    assert activate(client, second).status_code == 200
    current = next(s for s in app.state.store.state['sources'] if s['origin'] == 'brand-profile')
    assert current['snapshotId'] != previous_id
    assert app.state.store.source_repo.get_snapshot(previous_id)['content'] == previous_content
    restarted, other = make_client(tmp_path)
    sources = other.get('/api/workspace').json()['sources']
    assert len([s for s in sources if s['origin'] == 'brand-profile']) == 1
    assert next(s for s in sources if s['origin'] == 'brand-profile')['snapshotId'] == current['snapshotId']
    # Older activated installations are backfilled on start, without activating candidates.
    with restarted.state.store.atomic_change():
        restarted.state.store.state['sources'] = [s for s in sources if s['origin'] != 'brand-profile']
    _, migrated = make_client(tmp_path)
    assert any(s['origin'] == 'brand-profile' for s in migrated.get('/api/workspace').json()['sources'])
