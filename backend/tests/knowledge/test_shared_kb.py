"""KB-01..04 regressions, offline and with no provider calls."""
import copy
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.app import create_app
from backend.api.errors import ApiError
from backend.domains.knowledge.claim_report_boundary import validate_persisted_evidence
from backend.core.fixtures import TEMPLATE
from backend.domains.knowledge.research import ResearchService as BaseResearchService, upsert_sources
from backend.domains.knowledge.retrieval.provider import MockEmbeddingProvider
from backend.domains.knowledge.retrieval.service import RetrievalService
from backend.domains.knowledge.retrieval.vector_store import SQLiteBlobVectorStore
from backend.domains.knowledge.source_retrieval import snapshot, retrieve
from backend.domains.knowledge.fact_checker import FactCheckerService
from backend.storage.workspace import Store


class ResearchService(BaseResearchService):
    """Storage fixtures use an explicitly approved offline example host."""
    def __init__(self, *args, **kwargs):
        store = kwargs.get('store')
        if store is not None:
            store.state['sourceDomains'] = [dict(domain='example.org', policyStatus='allowlist',
                                                trustTier='C', categories=['khác'])]
        super().__init__(*args, **kwargs)


def empty_state():
    state = copy.deepcopy(TEMPLATE)
    state.update(sources=[], articles=[])
    return state


def test_search_attaches_only_selected_sources_to_target_article(tmp_path, monkeypatch):
    app = create_app(tmp_path / 'search.db', initial_state=empty_state(),
                     research_client=ResearchService(fetcher=Fetcher()))
    research = app.state.store.research_client
    app.state.store.state['sourceDomains'] = [dict(domain='example.org', policyStatus='allowlist',
                                                 trustTier='C', categories=['khác'])]
    app.state.store.state['articles'] = [dict(id='target', title='Coffee', status='draft')]
    first = research.fetch('https://example.org/a')['source']
    second = research.fetch('https://example.org/b')['source']
    monkeypatch.setattr(research, 'search_topic', lambda query, **kwargs: {
        'sources': [first], 'allSources': [first, second], 'skipped': [], 'coverage': 'sufficient'})
    response = app.state.api_handlers.dispatch('research/search', 'POST', {'query': 'coffee', 'articleId': 'target'},
                                               {'username': 'owner', 'role': 'owner'})
    assert [s['id'] for s in response['sources']] == [first['id']]
    assert {s['id'] for s in app.state.store.state['sources']} == {first['id']}
    assert {m['sourceId'] for m in app.state.store.state['articles'][0]['articleSources']} == {first['id']}
    restarted = Store(tmp_path / 'search.db')
    assert {s['id'] for s in restarted.state['sources']} == {first['id']}


class Fetcher:
    domains = ('example.org',)
    log_attempt = None

    def __init__(self):
        self.content = '# Research\n' + 'Coffee evidence uses clean water. ' * 100
        self.calls = 0

    def fetch(self, url, **kwargs):
        self.calls += 1
        return dict(title='Research', originalUrl=url, finalUrl=url, domain='example.org', content=self.content)


class CountingProvider(MockEmbeddingProvider):
    def __init__(self):
        super().__init__()
        self.passages = 0

    def embed_passages(self, texts, **kwargs):
        self.passages += len(texts)
        return super().embed_passages(texts, **kwargs)


def test_tenants_same_ids_and_urls_are_physically_isolated(tmp_path):
    stores = [Store(tmp_path / name / 'kb.db', initial_state=empty_state()) for name in ('a', 'b')]
    providers = [CountingProvider(), CountingProvider()]

    def ingest(index):
        store = stores[index]
        source = snapshot(dict(id='same', title='Same URL', originalUrl='https://example.org/a',
                               content=f'Coffee tenant {index} uses clean water.', origin='web'))
        store.state['sources'] = [source]
        store.save()
        service = RetrievalService(embedding_provider=providers[index], db_path_or_store=store)
        service.index_sources([source])
        return source

    with ThreadPoolExecutor(2) as pool:
        a, b = list(pool.map(ingest, (0, 1)))
    assert stores[0].source_repo.get_snapshot(b['snapshotId']) is None
    assert stores[1].source_repo.get_snapshot(a['snapshotId']) is None
    assert stores[0].source_repo.get_snapshot(a['snapshotId'])['content'] == a['content']
    assert all(p.passages for p in providers)


def test_blob_provenance_embedding_reuse_and_model_space(tmp_path):
    store = Store(tmp_path / 'kb.db', initial_state=empty_state())
    fetcher = Fetcher()
    research = ResearchService(store=store, fetcher=fetcher)
    first = research.fetch('https://example.org/a')['source']
    second = research.fetch('https://example.org/b')['source']
    assert first['snapshotId'] != second['snapshotId']
    assert first['blobId'] == second['blobId']
    with store.connect() as db:
        assert db.execute('SELECT count(*) FROM source_blobs').fetchone()[0] == 1
        assert db.execute('SELECT count(*) FROM source_snapshots').fetchone()[0] == 2
    provider = CountingProvider()
    service = RetrievalService(embedding_provider=provider, db_path_or_store=store)
    service.index_sources([first])
    count = provider.passages
    assert count > 0
    # New service and a second URL reuse persisted embeddings, not just process memory.
    RetrievalService(embedding_provider=provider, db_path_or_store=store).index_sources([second])
    service.index_sources([first])
    assert provider.passages == count
    research.fetch('https://example.org/a')
    # Tenant-bound reads recheck the active URL policy even for cached content.
    assert fetcher.calls == 3
    unchanged = research.fetch('https://example.org/a', refresh=True)['source']
    assert unchanged['snapshotId'] == first['snapshotId']
    service.index_sources([unchanged])
    assert provider.passages == count
    assert all(c['originalUrl'] == second['originalUrl'] for c in second['chunks'])
    # A changed embedding space must create its own cached passages.
    other = CountingProvider()
    other._model_id = 'mock:other-space'
    RetrievalService(embedding_provider=other, db_path_or_store=store).index_sources([first])
    assert other.passages == count
    vectors = SQLiteBlobVectorStore(store)
    assert vectors.get_embeddings('another-model', {c['id'] for c in first['chunks']}) == {}


def test_long_source_article_refs_roundtrip_refresh_and_invalidation(tmp_path):
    path = tmp_path / 'kb.db'
    app = create_app(path, initial_state=empty_state(), research_client=ResearchService(fetcher=Fetcher()))
    store = app.state.store
    api = app.state.api_handlers
    store.state['sourceDomains'] = [dict(domain='example.org', policyStatus='allowlist',
                                       trustTier='C', categories=['khác'])]
    # This test exercises persisted evidence references, independently of ingest UI.
    first = store.research_client.fetch('https://example.org/a')['source']
    selected = retrieve([first], 'coffee', top_k=1)['sources'][0]
    assert selected['content'] == first['content']
    assert len(selected['chunks']) < len(first['chunks'])
    refs = [store.source_repo.evidence_ref(selected)]
    from backend.domains.knowledge.article_sources import attach
    for aid in ('one', 'two'):
        article = dict(id=aid, title=aid, status='review', engine='ai', content=[], trace=[])
        attach(article, selected)
        store.state['articles'].append(article)
    store.save()
    with store.connect() as db:
        saved = json.loads(db.execute("SELECT data FROM articles WHERE id='one'").fetchone()[0])
    assert 'content' not in saved['evidenceSources'][0]
    assert saved['evidenceSources'][0]['_sourceRef']['snapshotId'] == first['snapshotId']
    restarted = Store(path)
    article = restarted.state['articles'][0]
    from backend.shared.crypto_utils import evidence_hash
    assert evidence_hash(article) == evidence_hash(store.state['articles'][0])
    assert article['evidenceSources'][0]['content'] == first['content']
    assert [c['id'] for c in article['evidenceSources'][0]['chunks']] == refs[0]['chunkIds']
    validate_persisted_evidence(restarted, article)
    app.state.store.research_client.fetcher.content += '\nNew evidence version.'
    changed = store.research_client.fetch('https://example.org/a', refresh=True)['source']
    assert changed['snapshotId'] != first['snapshotId']
    assert all(a['evidenceSources'][0]['snapshotId'] == first['snapshotId'] for a in store.state['articles'])
    assert store.source_repo.get_snapshot(first['snapshotId'])['content'] == first['content']
    target = store.state['articles'][0]
    target.update(verification={'id': 'old', 'complete': True}, approval={'id': 'approved'})
    result = api.dispatch('research/ingest', 'POST', {'articleIds': ['one'],
        'url': 'https://example.org/a', 'refresh': True}, {'username': 'owner', 'role': 'owner'})
    assert result['results'][0]['outcome'] == 'update_available', result
    assert target['evidenceSources'][0]['snapshotId'] == first['snapshotId']
    from backend.domains.knowledge.source_management import SourceManagement
    from backend.agent.content import digest
    member = target['articleSources'][0]
    SourceManagement(store, store.research_client).mutate_member(dict(articleId='one',
        membershipId=member['id'], action='adopt', token=digest(member)),
        {'username': 'owner', 'role': 'owner'})
    assert target['verification'] is None and target['approval'] is None
    assert target['verificationHistory'][0]['id'] == 'old'
    assert store.state['articles'][1]['evidenceSources'][0]['snapshotId'] == first['snapshotId']


@pytest.mark.parametrize('tamper', ['missing', 'quote', 'offset', 'hash', 'url', 'tier'])
def test_missing_or_tampered_evidence_fails_closed(tmp_path, tamper):
    store = Store(tmp_path / 'kb.db', initial_state=empty_state())
    research = ResearchService(store=store, fetcher=Fetcher())
    source = research.fetch('https://example.org/a')['source']
    if tamper == 'missing':
        source['snapshotId'] = 'sha256:missing'
    elif tamper == 'quote':
        source['chunks'][0]['quote'] = 'fabricated'
    elif tamper == 'offset':
        source['chunks'][0]['startOffset'] += 1
    elif tamper == 'hash':
        source['contentHash'] = 'sha256:tampered'
    elif tamper == 'url':
        source['originalUrl'] = 'https://example.org/other'
    else:
        source['chunks'][0]['trustTier'] = 'A'
    with pytest.raises((ApiError, ValueError)):
        validate_persisted_evidence(store, dict(engine='ai', evidenceSources=[source]))


def test_checker_does_not_write_embeddings_or_initialize_database(tmp_path, monkeypatch):
    class ReadStore:
        def save_embeddings(self, *args):
            pytest.fail('Checker must not save embeddings')

        def search(self, *args, **kwargs):
            return []

    monkeypatch.chdir(tmp_path)
    source = snapshot(dict(id='a', title='Evidence', originalUrl='https://example.org/a',
                           origin='web', trustTier='A', content='Coffee uses clean water.'))
    service = RetrievalService(vector_store=ReadStore(), embedding_provider=MockEmbeddingProvider())
    FactCheckerService(service).check_article(dict(id='a', title='Coffee', contentVersion=1,
        content=[dict(heading='Coffee', paragraphs=['Coffee uses clean water.'])], evidenceSources=[source]))
    FactCheckerService()
    assert list(tmp_path.iterdir()) == []


def test_scored_projection_keeps_evidence_hash_after_restart(tmp_path):
    path = tmp_path / 'kb.db'
    store = Store(path, initial_state=empty_state())
    source = ResearchService(store=store, fetcher=Fetcher()).fetch('https://example.org/a')['source']
    upsert_sources(store.state, [source])
    service = RetrievalService(embedding_provider=MockEmbeddingProvider(), db_path_or_store=store)
    selected = service.retrieve('coffee water', sources=[source], top_k=1).sources
    store.state['articles'] = [dict(id='article', evidenceSources=selected)]
    from backend.shared.crypto_utils import evidence_hash
    expected = evidence_hash(store.state['articles'][0])
    store.save()
    restored = Store(path).state['articles'][0]
    assert restored['evidenceSources'] == selected
    assert evidence_hash(restored) == expected


def test_dry_run_never_modifies_storage(tmp_path):
    from scripts.kb_storage_dry_run import inventory
    path = tmp_path / 'kb.db'
    store = Store(path, initial_state=empty_state())
    ResearchService(store=store, fetcher=Fetcher()).fetch('https://example.org/a')
    original = path.read_bytes()
    result = inventory(path)
    assert result['writes'] == 0 and result['existingBlobs'] == 1
    assert path.read_bytes() == original


def test_policy_missing_snapshot_and_nonliteral_quote_are_unverifiable():
    from backend.agent.evidence_policy import adjudicate_evidence, verify_quote_offsets
    source = snapshot(dict(id='a', title='A', originalUrl='https://www.fda.gov/a', origin='web',
                           trustTier='A', content='Coffee has a mass of 40 g.'))
    claim = dict(text=source['content'], claimType='numerical')
    assert adjudicate_evidence(claim, source['chunks'], snapshots={})['verdict'] == 'unverifiable'
    assert adjudicate_evidence(claim, source['chunks'], snapshots={'other': source['content']})['verdict'] == 'unverifiable'
    assert adjudicate_evidence(claim, source['chunks'],
        snapshots={source['snapshotId']: source['content']})['verdict'] == 'supported'
    chunk = {**source['chunks'][0], 'quote': 'Coffee has  a mass of 40 g.'}
    assert verify_quote_offsets(chunk, source['content'])[0] is False


def test_newsroom_service_owns_source_and_raw_storage(tmp_path):
    app = create_app(tmp_path / 'workspace.db', initial_state=empty_state())
    services = app.state.newsroom_services
    from backend.tests.newsroom.test_newsrooms import room_payload

    rooms = [app.state.newsrooms.create('user', name, room_payload(name)['brand']) for name in ('Tòa soạn A', 'Tòa soạn B')]
    first, second = (services.get(room['id'], room['name']) for room in rooms)
    assert first.store.path != second.store.path
    raw_a = first.store.research_client.fetcher.save_raw_html('sha256:same', b'A')
    raw_b = second.store.research_client.fetcher.save_raw_html('sha256:same', b'B')
    assert raw_a['sidecarPath'] != raw_b['sidecarPath']
    from pathlib import Path
    assert Path(raw_a['sidecarPath']).read_bytes() == b'A'
    assert Path(raw_b['sidecarPath']).read_bytes() == b'B'
    source = ResearchService(store=first.store, fetcher=Fetcher()).fetch('https://example.org/a')['source']
    upsert_sources(first.store.state, [source])
    first.store.save()
    assert first.api_handlers.dispatch('sources/' + source['id'], 'GET', {})['snapshotId'] == source['snapshotId']
    with pytest.raises(ApiError):
        second.api_handlers.dispatch('sources/' + source['id'], 'GET', {})
    with pytest.raises(ApiError):
        services.get('../escape', 'Invalid')


@pytest.mark.parametrize('room_id', ['../escape', 'a/b', 'a\\b', '', None, 'x' * 81, 'room"; DROP TABLE articles;--'])
def test_invalid_newsroom_id_is_rejected_before_creating_storage(tmp_path, room_id):
    app = create_app(tmp_path / 'workspace.db', initial_state=empty_state())
    services = app.state.newsroom_services
    before = set(tmp_path.rglob('*'))
    with pytest.raises(ApiError) as error:
        services.get(room_id, 'Invalid')
    assert error.value.status == 400
    assert services.services == {}
    assert set(tmp_path.rglob('*')) == before
