"""Offline tests for durable AI job queue, global concurrency limit, quota, and multi-process store sync."""

from __future__ import annotations

import copy
import time

import pytest

from backend.api.errors import ApiError
from backend.core.ai_queue import AIJobQueue
from backend.core.runtime import tick
from backend.storage.workspace import Store


def test_ai_queue_enforces_concurrency_dedup_quota_and_positions(tmp_path):
    store = Store(str(tmp_path / "queue.sqlite3"))
    q = AIJobQueue(store, max_concurrent=2, max_per_user=2, lease_seconds=30.0)

    # Enqueue 4 articles across 2 users (alice x2, bob x2)
    j1 = q.enqueue("nr1", "art-1", actor="alice", enforce_user_quota=True)
    j2 = q.enqueue("nr1", "art-2", actor="alice", enforce_user_quota=True)
    assert j1["queuePosition"] == 1 and not j1["deduplicated"]
    assert j2["queuePosition"] == 2

    # Deduplication returns existing job instead of creating duplicate or tripping quota
    dup = q.enqueue("nr1", "art-1", actor="alice", enforce_user_quota=True)
    assert dup["id"] == j1["id"] and dup["deduplicated"] is True

    # Per-user quota blocks alice's 3rd concurrent article (429), while bob can still enqueue
    with pytest.raises(ApiError) as exc:
        q.enqueue("nr1", "art-3", actor="alice", enforce_user_quota=True)
    assert exc.value.status == 429

    j3 = q.enqueue("nr2", "art-3", actor="bob", enforce_user_quota=True)
    j4 = q.enqueue("nr2", "art-4", actor="bob", enforce_user_quota=True)
    assert j3["queuePosition"] == 3 and j4["queuePosition"] == 4

    # Claiming respects global max_concurrent=2 across ALL newsrooms
    claimed = q.claim_next("worker-1", limit=5)
    assert len(claimed) == 2
    assert [c["articleId"] for c in claimed] == ["art-1", "art-2"]

    # Another worker gets 0 slots while 2 are running
    assert q.claim_next("worker-2", limit=2) == []

    # Remaining queued positions shifted cleanly to 1 and 2
    assert q.queue_positions("nr2") == {"art-3": 1, "art-4": 2}
    assert q.queue_positions("nr1") == {}

    # Completing art-1 frees 1 slot -> worker-2 claims art-3
    q.complete(claimed[0]["id"], "worker-1")
    next_claimed = q.claim_next("worker-2", limit=2)
    assert len(next_claimed) == 1 and next_claimed[0]["articleId"] == "art-3"

    stats = q.stats()
    assert stats["running"] == 2
    assert stats["queued"] == 1
    assert stats["completed"] == 1
    assert stats["activeWorkers"] == 2


def test_ai_queue_reclaims_expired_leases_and_handles_cross_process_stop(tmp_path):
    store = Store(str(tmp_path / "lease.sqlite3"))
    q = AIJobQueue(store, max_concurrent=2, lease_seconds=5.0)

    q.enqueue("nr1", "art-crash", actor="alice", max_attempts=2)
    t0 = 1000.0
    claimed = q.claim_next("dead-worker", limit=1, now_ts=t0)
    assert len(claimed) == 1 and claimed[0]["attempts"] == 1

    # Lease expires after 5s -> reclaimed back to queued (attempt 1 < 2)
    rec = q.reclaim_expired(now_ts=t0 + 10.0)
    assert rec == {"requeued": 1, "failed": 0}

    # Claimed again (attempt 2), expires again -> marked failed cleanly
    claimed2 = q.claim_next("dead-worker-2", limit=1, now_ts=t0 + 11.0)
    assert len(claimed2) == 1 and claimed2[0]["attempts"] == 2
    rec2 = q.reclaim_expired(now_ts=t0 + 20.0)
    assert rec2 == {"requeued": 0, "failed": 1}
    assert q.stats()["failed"] == 1

    # Cross-process live activity & stop flag
    q.upsert_live_activity("nr1", "art-live", {"node": "writer", "message": "Đang viết..."})
    act = q.get_live_activity("nr1", "art-live")
    assert act["node"] == "writer" and not act.get("stopRequested")
    q.request_stop("nr1", "art-live")
    assert q.is_stop_requested("nr1", "art-live") is True
    assert q.get_live_activity("nr1", "art-live")["stopRequested"] is True
    q.clear_live_activity("nr1", "art-live")
    assert q.get_live_activity("nr1", "art-live") is None


def test_multiprocess_store_sync_and_non_conflicting_concurrent_writes(tmp_path):
    db_file = str(tmp_path / "shared.sqlite3")
    proc_a = Store(db_file)
    proc_b = Store(db_file)

    # Process B creates article B and commits (advances DB generation)
    art_b = copy.deepcopy(proc_b.state["articles"][0])
    art_b["id"] = "from-worker-b"
    art_b["title"] = "Bài từ AI Worker"
    proc_b.state["articles"].append(art_b)
    proc_b.save()

    # Process A (stale in-memory generation!) edits article A and saves -> MUST merge cleanly without 409!
    art_a = copy.deepcopy(proc_a.state["articles"][0])
    art_a["id"] = "from-web-a"
    art_a["title"] = "Bài từ FastAPI Web"
    proc_a.state["articles"].append(art_a)
    proc_a.save()

    ids_a = {a["id"] for a in proc_a.state["articles"]}
    assert "from-worker-b" in ids_a and "from-web-a" in ids_a

    # Process B syncs via sync_if_stale() and sees Process A's article immediately
    assert proc_b.sync_if_stale(force=True) is True
    ids_b = {a["id"] for a in proc_b.state["articles"]}
    assert "from-worker-b" in ids_b and "from-web-a" in ids_b

    # Conflicting edit on the SAME article MUST still raise ApiError(409) to protect edits
    target_b = next(a for a in proc_b.state["articles"] if a["id"] == "from-web-a")
    target_b["title"] = "Sửa từ worker"
    proc_b.save()

    target_a = next(a for a in proc_a.state["articles"] if a["id"] == "from-web-a")
    target_a["title"] = "Sửa xung đột từ web"
    with pytest.raises(ApiError) as exc:
        proc_a.save()
    assert exc.value.status == 409


def test_runtime_tick_respects_ai_queue_concurrency_limit(tmp_path, monkeypatch):
    store = Store(str(tmp_path / "rt.sqlite3"))
    q = AIJobQueue(store, max_concurrent=2)
    store.ai_queue = q
    store.newsroom_id = "room-1"

    base = copy.deepcopy(store.state["articles"][0])
    store.state["articles"] = []
    for i in range(4):
        art = copy.deepcopy(base)
        art["id"] = f"ai-{i}"
        art["engine"] = "ai"
        art["status"] = "writing"
        art["stageIndex"] = 0
        store.state["articles"].append(art)
    store.save()

    in_flight = []
    peak = [0]

    def fake_advance(candidate, input_state, ai_client, research_client=None, **kwargs):
        in_flight.append(candidate["id"])
        peak[0] = max(peak[0], len(in_flight))
        time.sleep(0.05)
        candidate["status"] = "review"
        in_flight.remove(candidate["id"])

    monkeypatch.setattr("backend.core.runtime.advance", fake_advance)
    tick(store, object(), newsroom_id="room-1", ai_queue=q)
    # Only 2 ran in the first tick batch; the other 2 remain queued cleanly!
    assert peak[0] <= 2
    completed_first = sum(1 for a in store.state["articles"] if a["status"] == "review")
    assert completed_first == 2
    assert q.stats()["queued"] == 2

    # Second tick drains the remaining 2!
    tick(store, object(), newsroom_id="room-1", ai_queue=q)
    assert all(a["status"] == "review" for a in store.state["articles"])
    assert q.stats()["completed"] == 4


def test_non_blocking_tick_avoids_head_of_line_blocking(tmp_path, monkeypatch):
    import threading

    store = Store(tmp_path / "nb.sqlite3")
    q = AIJobQueue(store, max_concurrent=4)
    store.ai_queue = q
    base = copy.deepcopy(store.state["articles"][0])
    store.state["articles"] = []
    for aid in ("slow-1", "fast-2"):
        art = copy.deepcopy(base)
        art["id"] = aid
        art["engine"] = "ai"
        art["status"] = "checking"
        art["stageIndex"] = 1
        store.state["articles"].append(art)
    store.save()

    release_slow = threading.Event()
    fast_steps = []

    def fake_advance(candidate, input_state, ai_client, research_client=None, **kwargs):
        if candidate["id"] == "slow-1":
            release_slow.wait(timeout=3.0)
            candidate["status"] = "review"
        else:
            fast_steps.append(len(fast_steps) + 1)
            if len(fast_steps) >= 2:
                candidate["status"] = "review"

    monkeypatch.setattr("backend.core.runtime.advance", fake_advance)
    # First non-blocking tick claims both; fast-2 finishes step 1 & requeues while slow-1 is still blocked!
    tick(store, object(), newsroom_id="room-nb", ai_queue=q, non_blocking=True)
    deadline = time.time() + 2.0
    while len(fast_steps) < 1 and time.time() < deadline:
        time.sleep(0.02)
    assert len(fast_steps) == 1
    # Wait for fast-2 to requeue itself, then tick again while slow-1 is STILL running!
    while q.stats()["queued"] < 1 and time.time() < deadline:
        time.sleep(0.02)
    tick(store, object(), newsroom_id="room-nb", ai_queue=q, non_blocking=True)
    while len(fast_steps) < 2 and time.time() < deadline:
        time.sleep(0.02)
    assert len(fast_steps) == 2
    release_slow.set()
    while q.stats()["completed"] < 2 and time.time() < time.time() + 2.0:
        if q.stats()["completed"] >= 2:
            break
        time.sleep(0.02)
    assert q.stats()["completed"] == 2
