import copy
import threading
from contextlib import contextmanager

import pytest

from backend.domains.knowledge.domain_registry_migration import (
    MIGRATION_KEY, migrate_saved_source_domains,
)


class MemoryStore:
    newsroom_id = 'room'

    def __init__(self, **state):
        self.lock = threading.RLock()
        self.state = {'sources': [], 'articles': [], **state}

    @contextmanager
    def atomic_change(self):
        before = copy.deepcopy(self.state)
        try:
            yield
        except BaseException:
            self.state = before
            raise


def web(url='https://www.example.com/page', **extra):
    return {'id': 'saved', 'title': 'Saved page', 'collection': 'Web', 'origin': 'web', 'originalUrl': url,
            'trustTier': 'B', 'categories': ['science'], **extra}


def test_transfer_exact_hosts_metadata_and_conservative_tier():
    store = MemoryStore(sources=[web(organization='Publisher', sourceType='news_media',
        license='CC BY', usageBasis='Existing terms', finalUrl='https://cdn.example.com/page'),
        web(trustTier='C', categories=['health'])])
    result = migrate_saved_source_domains(store)
    by_host = {r['domain']: r for r in result}
    assert set(by_host) == {'www.example.com', 'cdn.example.com'}
    record = by_host['www.example.com']
    assert record['trustTier'] == 'C'
    assert record['categories'] == ['health', 'science']
    assert record['organization'] == 'Publisher' and record['sourceType'] == 'news_media'
    assert record['approvalBasis']['observedTiers'] == ['B', 'C']
    assert record['approvalBasis']['usageMetadata'][0]['license'] == 'CC BY'
    assert record['checks'] == {} and record['checkedAt'] is None
    assert record['newsroomId'] == 'room'


@pytest.mark.parametrize('decision', [
    {'policyStatus': 'blocklist'}, {'policyStatus': 'allowlist', 'archivedAt': 'past'},
    {'policyStatus': 'allowlist', 'trustTier': 'A'},
])
def test_existing_decisions_are_untouched(decision):
    existing = {'domain': 'www.example.com', **decision}
    store = MemoryStore(sources=[web()], sourceDomains=[copy.deepcopy(existing)])
    assert migrate_saved_source_domains(store) == []
    assert store.state['sourceDomains'] == [existing]


def test_excludes_discovery_brand_and_invalid_urls_and_is_one_time():
    store = MemoryStore(sources=[web('http://invalid.test'), web('https://brand.test', origin='brand-profile')],
        discoveryCandidates=[web('https://snippet.test')], articles=[{
            'evidenceSources': [web('https://selected.test')],
            'articleSources': [dict(sourceKind='external_source', contentStatus='ready',
                originalUrl='https://member.test/path'),
                dict(removedAt='past', selectedSource=web('https://removed.test'))]}])
    result = migrate_saved_source_domains(store)
    assert {r['domain'] for r in result} == {'selected.test', 'member.test'}
    assert next(r for r in result if r['domain'] == 'member.test')['trustTier'] == 'C'
    before = copy.deepcopy(store.state)
    store.state['sources'].append(web('https://later.test'))
    assert migrate_saved_source_domains(store) == []
    assert store.state['sourceDomains'] == before['sourceDomains']
    assert store.state[MIGRATION_KEY] == before[MIGRATION_KEY]


def test_fallback_only_applies_to_domains_with_saved_urls():
    store = MemoryStore(sources=[web(trustTier=None)])
    result = migrate_saved_source_domains(store, [
        {'domain': 'www.example.com', 'tier': 'A'}, {'domain': 'unused.test', 'tier': 'B'}])
    assert len(result) == 1 and result[0]['trustTier'] == 'A'
    assert result[0]['approvalBasis']['tierBasis'] == 'legacy_policy'


def test_app_runs_migration_and_persists_cutoff(tmp_path):
    from backend.app import create_app
    from backend.core.fixtures import TEMPLATE
    from backend.domains.knowledge.source_retrieval import snapshot
    state = copy.deepcopy(TEMPLATE)
    state.update(articles=[], sources=[snapshot(web(content='Saved source text. ' * 30))])
    state.pop('sourceDomains', None)
    path = tmp_path / 'migration.sqlite3'
    app = create_app(path, initial_state=state)
    assert app.state.store.research_client.domains == ('www.example.com',)
    first = copy.deepcopy(app.state.store.state[MIGRATION_KEY])
    reopened = create_app(path)
    assert reopened.state.store.state[MIGRATION_KEY] == first
    assert len(reopened.state.store.state['domainDecisionHistory']) == 1
