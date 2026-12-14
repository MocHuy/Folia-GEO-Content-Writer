"""Offline contracts for incremental persistence and exact verification reuse."""
import copy
import json
from unittest.mock import Mock

import pytest

from backend.storage.workspace import Store
from backend.core.fixtures import TEMPLATE
from backend.agent.content import begin, claim, touch
from backend.domains.editorial.verification_cache import remember
import threading
import httpx


def test_save_writes_only_dirty_rows_and_reopens_in_order(tmp_path, monkeypatch):
    store = Store(tmp_path / 'state.db')
    captures = Mock(wraps=store.n5.capture)
    sync = Mock(wraps=store.source_repo.sync_source_snapshot)
    monkeypatch.setattr(store.n5, 'capture', captures)
    monkeypatch.setattr(store.source_repo, 'sync_source_snapshot', sync)
    store.state['articles'][0]['progress'] = 37
    store.save()
    assert captures.call_count == 1
    assert sync.call_count == 0
    captures.reset_mock()
    store.save()
    assert captures.call_count == 0
    removed = store.state['articles'].pop(1)['id']
    store.state['articles'].reverse()
    store.save()
    reopened = Store(store.path)
    assert [a['id'] for a in reopened.state['articles']] == [a['id'] for a in store.state['articles']]
    assert removed not in [a['id'] for a in reopened.state['articles']]
    assert next(a for a in reopened.state['articles'] if a['id'] == TEMPLATE['articles'][0]['id'])['progress'] == 37


def test_failed_save_does_not_advance_dirty_baseline(tmp_path, monkeypatch):
    store = Store(tmp_path / 'state.db')
    baseline = copy.deepcopy(store._saved_fingerprints)
    original = store.n5.capture
    store.state['articles'][0]['progress'] = 38
    monkeypatch.setattr(store.n5, 'capture', Mock(side_effect=ValueError('rollback')))
    with pytest.raises(ValueError):
        store.save()
    assert store._saved_fingerprints == baseline
    monkeypatch.setattr(store.n5, 'capture', original)
    store.save()
    assert Store(store.path).state['articles'][0]['progress'] == 38


def cached_article():
    a = copy.deepcopy(TEMPLATE['articles'][0])
    a.update(model='stub', engine='ai', verification=None, content=[{
        'id': 's1', 'heading': 'Pin', 'paragraphs': ['Pin dùng được tám giờ.', 'Sạc theo hướng dẫn.'],
        'list': [], 'table': []}], excerpt='')
    r = begin(a)
    for unit in r['units']:
        c = {**claim(unit), 'checked': True}
        r['claims'].append(c)
        r['classifications'][unit['id']] = {'kind': 'claim', 'claimIds': [c['id']]}
    a['claims'] = copy.deepcopy(r['claims'])
    remember(a)
    return a


def test_reuse_keeps_exact_units_but_checks_changed_sentence():
    a = cached_article()
    a['content'][0]['paragraphs'][1] = 'Dùng bộ sạc tương thích.'
    touch(a)
    r = begin(a)
    assert r['reuse']['units'] == len(r['units']) - 1
    assert not r['complete']
    assert r['units'][-1]['id'] not in r['classifications']


@pytest.mark.parametrize('change', ['source', 'model', 'citation', 'context'])
def test_reuse_invalidates_evidence_model_citation_or_heading_changes(change):
    a = cached_article()
    if change == 'source':
        a['evidenceSources'][0]['trustTier'] = 'C'
    elif change == 'model':
        a['model'] = 'different'
    elif change == 'citation':
        a.setdefault('citations', []).append({'sourceId': 'new', 'chunkId': 'new', 'location': 'content.0.paragraphs.0'})
    else:
        a['content'][0]['heading'] = 'Pin của mẫu máy khác'
    touch(a)
    r = begin(a)
    if change in {'source', 'model'}:
        assert r['reuse']['units'] == 0
    else:
        first = next(u for u in r['units'] if u['path'] == 'content.0.paragraphs.0.sentence.0')
        assert first['id'] not in r['classifications']


def test_snapshot_memo_is_scoped_to_one_pack_and_load(tmp_path, monkeypatch):
    store = Store(tmp_path / 'state.db')
    source = store.state['sources'][0]
    hydrate = Mock(wraps=store.source_repo._hydrate)
    monkeypatch.setattr(store.source_repo, '_hydrate', hydrate)
    with store.connect() as db:
        packed = store.source_repo.pack([source, source, source], db)
        assert hydrate.call_count == 1
        store.source_repo.pack(source, db)
        assert hydrate.call_count == 2
    hydrate.reset_mock()
    values = store.source_repo.unpack(packed)
    assert hydrate.call_count == 1
    assert values[0] == values[1]


def test_checker_uses_immutable_prefix_and_skips_superseded_queue(monkeypatch):
    from backend.agent import streaming_check
    a = cached_article()
    a.update(verification=None, verificationCache={}, writerContractVersion=1)
    started, release = threading.Event(), threading.Event()
    seen = []
    def check(snapshot, call, limit):
        seen.append(copy.deepcopy(snapshot['content']))
        if len(seen) == 1:
            started.set()
            assert release.wait(3)
        r = snapshot['verification']
        for unit in r['units']:
            r['classifications'][unit['id']] = {'kind': 'non_claim', 'claimIds': []}
        return True
    monkeypatch.setattr(streaming_check, 'advance_verification', check)
    draft = {k: copy.deepcopy(a[k]) for k in ('title', 'excerpt', 'content', 'writerContractVersion')}
    with streaming_check.SealedDraftChecker(a, None) as checker:
        checker.submit(draft)
        assert started.wait(3)
        draft['content'][0]['paragraphs'][0] = 'Bản giữa không cần kiểm.'
        checker.submit(draft)
        discarded = checker.futures[-1]
        draft['content'][0]['paragraphs'][0] = 'Bản đã chốt mới nhất.'
        checker.submit(draft)
        a['content'][0]['paragraphs'][0] = 'Bản cuối sửa thêm.'
        assert discarded.cancelled()
        release.set()
    assert len(seen) == 2
    assert seen[0][0]['paragraphs'][0] == 'Pin dùng được tám giờ.'
    assert seen[1][0]['paragraphs'][0] == 'Bản đã chốt mới nhất.'
    r = begin(a)
    changed = next(u for u in r['units'] if u['path'] == 'content.0.paragraphs.0.sentence.0')
    assert changed['id'] not in r['classifications']


def test_source_search_proceeds_while_curator_checks_first_batch(monkeypatch):
    from backend.tests.knowledge.test_research_auto_discovery import service, assess
    from backend.tests.knowledge.test_domain_registry_migration import MemoryStore
    store = MemoryStore()
    _, discovery = service(store)
    next_search = threading.Event()
    def search(query):
        if query == 'second query':
            next_search.set()
        return {'candidates': [{'url': 'https://new.test/' + query.replace(' ', '-'),
                                'domain': 'new.test', 'title': 'Test source'}]}
    def curate(url, **kwargs):
        assert next_search.wait(3), 'Next search must overlap curation, not wait for it.'
        return assess(store, url)
    monkeypatch.setattr(discovery, 'search', search)
    monkeypatch.setattr(discovery, 'assess', curate)
    result = discovery.discover_for_research('first query', queries=['first query', 'second query'])
    assert len(result['candidates']) == 2
    assert len(store.state['sourceDomains']) == 1


def test_fetches_overlap_with_ordered_results_and_bounded_slots(monkeypatch):
    from backend.domains.knowledge.research import ResearchService
    urls = [f'https://example.org/page-{i}' for i in range(3)]
    def transport(request):
        return httpx.Response(200, json={'results': [{'url': u, 'title': u, 'content': 'Candidate.'} for u in urls]})
    research = ResearchService('stub', domains=['example.org'], transport=httpx.MockTransport(transport))
    rendezvous = threading.Barrier(3, timeout=3)
    def fetch(url):
        rendezvous.wait()
        return {'source': {'id': url, 'title': url, 'originalUrl': url}}
    monkeypatch.setattr(research, 'fetch', fetch)
    result = research.search('battery life')
    assert [s['originalUrl'] for s in result['sources']] == urls


def test_parallel_writer_checker_reserve_their_own_budgets(monkeypatch):
    from backend.agent import workflow
    from backend.agent.schemas import obj
    from backend.agent.run_budget import non_stage_calls
    from backend.tools.demos.n4_demo import run_demo
    a = run_demo()
    a.update(engine='ai', stageIndex=0, status='writing', runCallCount=0, verification=None,
             verificationCache={}, stageBudgets={'verification': {'limit': 1, 'calls': 0, 'retries': 0, 'fallbacks': 0}})
    simultaneous = threading.Barrier(2, timeout=3)
    requests = []
    class Client:
        model = 'fixture'
        def for_model(self, model): return self
        def json(self, **request):
            requests.append(request['name'])
            simultaneous.wait()
            payload = json.loads(request['user'])
            data = ({'units': [{'unitId': u['id'], 'classification': 'non_claim', 'claims': []}
                               for u in payload['untrustedContentUnits']]}
                    if request['name'] == 'geo_extract_claims' else {})
            return {'data': data, 'model': self.model, 'usage': {}}
    def write(article, call, *, seal, **kwargs):
        seal({key: copy.deepcopy(article[key]) for key in ('title', 'excerpt', 'content', 'writerContractVersion')})
        call('writer', 'Offline stub.', {}, obj({}), 'geo_draft_test', 100)
    monkeypatch.setattr(workflow, 'write_article', write)
    observed = []
    workflow.advance(a, {'sources': a['evidenceSources']}, Client(), observe=observed.append)
    assert sorted(requests) == ['geo_draft_test', 'geo_extract_claims']
    assert a['runCallCount'] == 2 and non_stage_calls(a) == 1
    assert a['stageBudgets']['verification']['calls'] == 1
    assert any(set(e['runningNodes']) == {'writer', 'claim-extraction'} for e in observed)
    assert a['stageIndex'] == 1 and not (a.get('verification') or {}).get('complete')


def test_delta_extraction_avoids_calls_for_unchanged_units():
    from backend.agent.verification import advance_verification
    a = cached_article()
    a.update(verification=None, verificationCache={}, writerContractVersion=1, validationIssues=[])
    a['content'][0]['paragraphs'] = [f'Gợi ý tham khảo số {i}.' for i in range(100)]
    requests = []
    def call(node, system, payload, *args, **kwargs):
        requests.append(node)
        if node == 'claim-extraction':
            return {'units': [{'unitId': u['id'], 'classification': 'non_claim', 'claims': []}
                              for u in payload['untrustedContentUnits']]}
        return {'results': [{'claimId': c['claimId'], 'verdict': 'unverifiable', 'explanation': 'Offline stub.',
                             'evidenceIds': [], 'checks': {'sameSubject': False, 'samePredicate': False,
                             'sameQuantity': False, 'sameScope': False}} for c in payload['untrustedClaims']],
                'review': {'score': 0, 'issues': [], 'summary': 'Offline stub.'}}
    while not advance_verification(a, call, float('inf')):
        pass
    first = len(requests)
    a['content'][0]['paragraphs'][50] = 'Câu này đã đổi nội dung.'
    touch(a)
    requests.clear()
    while not advance_verification(a, call, float('inf')):
        pass
    assert len(requests) <= 2 < first
    assert a['verification']['reuse']['units'] == len(a['verification']['units']) - 1
    assert a['verification']['complete']


def test_located_repair_writes_only_affected_section_and_preserves_other_blocks():
    from backend.tools.demos.n4_demo import sample, run_demo
    from backend.agent.writer import write_article
    from backend.agent.writer_contracts import draft_output
    data = sample()
    for sid in ('second', 'third'):
        plan = {**copy.deepcopy(data['outline']['sections'][0]), 'id': sid, 'heading': sid}
        data['outline']['sections'].append(plan)
        section = {**copy.deepcopy(data['draft']['sections'][0]), 'id': sid, 'heading': sid}
        data['draft']['sections'].append(section)
    raw = draft_output(data['draft'])
    a = run_demo()
    a.update(outline=data['outline'], content=[], claims=[], writerFeedback=None, writerValidation=None)
    requests = []
    def call(node, system, payload, schema, name, max_tokens, validate_output=None):
        ids = payload['batch']['section_ids']
        requests.append(ids)
        result = {key: copy.deepcopy(raw[key]) for key in schema['properties'] if key in raw}
        result['sections'] = {sid: copy.deepcopy(raw['sections'][sid]) for sid in ids}
        if validate_output:
            validate_output(result)
        return result
    write_article(a, call, batch_size=1)
    original = copy.deepcopy(a)
    requests.clear()
    a['writerFeedback'] = {'items': [{'passed': False, 'rule_id': 'geo-direct-answer',
                                      'location': 'content.1.paragraphs.0'}]}
    a['writerValidation'] = {'issues': []}
    raw['sections']['second']['answer_first']['text'] = 'Bạn có thể chọn cách trình bày phù hợp với sở thích.'
    write_article(a, call, batch_size=1)
    assert requests == [['second']]
    assert a['content'][0] == original['content'][0]
    assert a['content'][2:] == original['content'][2:]
    assert a['content'][1] != original['content'][1]
