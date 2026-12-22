import copy
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.api.errors import ApiError
from backend.storage.workspace import Store
from backend.agent.content import touch


def test_revisions_are_immutable_backfilled_and_old_store_cannot_overwrite(tmp_path):
    path = tmp_path / 'workspace.sqlite3'
    store = Store(path)
    first = store.n5.revisions('a1')[0]
    old_title = first['title']
    article = store.state['articles'][0]
    article['title'] = 'Tiêu đề sửa thành phiên bản mới'
    touch(article)
    store.save()
    revisions = Store(path).n5.revisions('a1')
    assert len(revisions) == 2 and revisions[0]['title'] == old_title
    assert revisions[-1]['contentVersion'] > first['contentVersion']
    with pytest.raises(sqlite3.IntegrityError), store.connect() as db:
        db.execute('DELETE FROM n5_revisions')
    second = Store(path)
    second.state['brand']['tagline'] = 'Thay đổi bởi tiến trình hai'
    second.save()
    with pytest.raises(ApiError, match='Workspace'):
        store.save()
    assert Store(path).state['brand']['tagline'] == 'Thay đổi bởi tiến trình hai'


def test_job_restart_checkpoint_attempts_and_stale_lease(tmp_path):
    path = tmp_path / 'workspace.sqlite3'
    repo = Store(path).n5
    job = repo.enqueue(kind='visibility', scope='measurement:one', key='m1',
                       payload={'task': 'prompt-1', 'usage': {'calls': 0}}, actor='N2', approved=True)
    first = repo.claim(job['id'], 'worker-1', lease_seconds=5, clock=100)
    repo.finish(job['id'], first['leaseToken'], state='queued', checkpoint={'promptIndex': 1}, clock=101)
    restarted = Store(path).n5
    assert restarted.job(job['id'])['checkpoint'] == {'promptIndex': 1}
    second = restarted.claim(job['id'], 'worker-2', lease_seconds=5, clock=102)
    restarted.heartbeat(job['id'], second['leaseToken'], checkpoint={'usage': {'calls': 1}}, lease_seconds=5, clock=103)
    assert restarted.job(job['id'])['checkpoint']['usage']['calls'] == 1
    restarted.recover(clock=108)
    third = restarted.claim(job['id'], 'worker-3', lease_seconds=5, clock=109)
    with pytest.raises(ApiError):
        restarted.finish(job['id'], second['leaseToken'], result={'bad': True}, clock=110)
    completed = restarted.finish(job['id'], third['leaseToken'], result={'score': 1}, clock=110)
    assert completed['state'] == 'succeeded' and len(restarted.attempts(job['id'])) == 3
    assert restarted.recover(clock=9999) == []
    assert restarted.job(job['id'])['result'] == {'score': 1}


def test_claim_atomic_scope_serialization_and_cms_crash_is_uncertain(tmp_path):
    store = Store(tmp_path / 'workspace.sqlite3')
    repo = store.n5
    first = repo.enqueue(kind='wordpress', scope='site:1:post:2', key='p1', payload={}, actor='writer', approved=True)
    second = repo.enqueue(kind='wordpress', scope='site:1:post:2', key='p2', payload={}, actor='writer', approved=True)
    def claim(job):
        try:
            return repo.claim(job['id'], 'worker', lease_seconds=5, clock=10)
        except ApiError:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, [first, second]))
    assert sum(r is not None for r in results) == 1
    assert repo.recover(clock=16)[0]['state'] == 'uncertain'
    queued = first if repo.job(first['id'])['state'] == 'queued' else second
    with pytest.raises(ApiError):
        repo.claim(queued['id'], 'worker', clock=17)


def test_job_key_conflict_and_append_only_audit(tmp_path):
    store = Store(tmp_path / 'workspace.sqlite3')
    repo = store.n5
    options = dict(kind='visibility', scope='p', key='same', actor='N2', approved=True)
    first = repo.enqueue(**options, payload={'query': 'a'})
    assert repo.enqueue(**options, payload={'query': 'a'})['id'] == first['id']
    with pytest.raises(ApiError):
        repo.enqueue(**options, payload={'query': 'b'})
    with pytest.raises(sqlite3.IntegrityError), store.connect() as db:
        db.execute('UPDATE n5_audit SET at=?', ('forged',))


def test_delete_first_article_only_updates_shifted_positions_without_repacking(tmp_path, monkeypatch):
    path = tmp_path / 'workspace.sqlite3'
    store = Store(path)
    base = copy.deepcopy(store.state['articles'][0])
    extra1 = {**copy.deepcopy(base), 'id': 'a-extra-1', 'title': 'Bài mẫu thêm 1'}
    extra2 = {**copy.deepcopy(base), 'id': 'a-extra-2', 'title': 'Bài mẫu thêm 2'}
    store.state['articles'].extend([extra1, extra2])
    store.save()

    pack_calls = []
    capture_calls = []
    orig_pack = store.source_repo.pack
    orig_capture = store.n5.capture

    def spy_pack(*args, **kwargs):
        pack_calls.append(args[0])
        return orig_pack(*args, **kwargs)

    def spy_capture(db, article, brand):
        capture_calls.append(article['id'])
        return orig_capture(db, article, brand)

    monkeypatch.setattr(store.source_repo, 'pack', spy_pack)
    monkeypatch.setattr(store.n5, 'capture', spy_capture)

    removed_id = store.state['articles'][0]['id']
    expected_ids = [a['id'] for a in store.state['articles'][1:]]
    store.state['articles'].pop(0)
    store.save()

    assert pack_calls == []
    assert capture_calls == []

    reloaded = Store(path)
    assert [a['id'] for a in reloaded.state['articles']] == expected_ids
    assert removed_id not in [a['id'] for a in reloaded.state['articles']]


def test_concurrent_delete_and_edit_different_articles_merges_without_false_conflict(tmp_path):
    path = tmp_path / 'workspace.sqlite3'
    first = Store(path)
    base = copy.deepcopy(first.state['articles'][0])
    first.state['articles'].append({**copy.deepcopy(base), 'id': 'a-second', 'title': 'Bài thứ hai'})
    first.save()

    second = Store(path)
    removed_id = second.state['articles'][0]['id']
    # Process 1 edits the appended article.
    first.state['articles'][-1]['title'] = 'Bài thứ hai đã cập nhật'
    touch(first.state['articles'][-1])
    first.save()

    # Process 2 (with stale generation) deletes first article, shifting all remaining indexes.
    second.state['articles'].pop(0)
    second.save()

    reloaded = Store(path)
    ids = [a['id'] for a in reloaded.state['articles']]
    assert removed_id not in ids
    assert reloaded.state['articles'][-1]['id'] == 'a-second'
    assert reloaded.state['articles'][-1]['title'] == 'Bài thứ hai đã cập nhật'
