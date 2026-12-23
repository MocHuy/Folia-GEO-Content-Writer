"""One-process workflow ticking with an optimistic stale-result check."""

import copy
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context
from functools import partial
from uuid import uuid4

from backend.agent.content import invalidate
from backend.agent.workflow import advance, log
from backend.core.fixtures import demo_step
from backend.contracts.llm_contracts import ProviderError
from backend.domains.editorial.content_calendar import CALENDAR_PARALLELISM, checkpoint, model_constraints
from backend.core.workflow_failures import STAGE_LABELS, workflow_failure_message

ACTIVE = {"researching", "writing", "checking"}
logger = logging.getLogger(__name__)
WORKER_ID = f"worker-{os.getpid()}-{uuid4().hex[:6]}"
_EXECUTOR_LOCK = threading.Lock()
_EXECUTORS: dict[int, ThreadPoolExecutor] = {}


def _shared_executor(max_workers: int) -> ThreadPoolExecutor:
    size = max(2, int(max_workers or 2))
    with _EXECUTOR_LOCK:
        pool = _EXECUTORS.get(size)
        if pool is None:
            pool = ThreadPoolExecutor(max_workers=size, thread_name_prefix='folio-ai')
            _EXECUTORS[size] = pool
        return pool


def tick(store, ai_client, *, on_failure=None, newsroom_id=None, membership=None, ai_queue=None, worker_id=None, non_blocking=False):
    queue = ai_queue if ai_queue is not None else getattr(store, "ai_queue", None)
    nr_id = newsroom_id or getattr(store, "newsroom_id", "default")
    wid = worker_id or WORKER_ID

    if getattr(store, "managed_schema", False):
        store.sync_if_stale(force=True)

    run = partial(
        _tick_article,
        store,
        ai_client,
        on_failure=on_failure,
        newsroom_id=newsroom_id,
        membership=membership,
        ai_queue=queue,
        worker_id=wid,
    )
    with store.lock:
        if not hasattr(store, 'live_activity'):
            store.live_activity = {}
        active = [article for article in store.state["articles"] if article["status"] in ACTIVE]
        demo_ids = [a['id'] for a in active if a.get('engine') != 'ai']
        ai_active = [a for a in active if a.get('engine') == 'ai']
        scheduled = [a['id'] for a in ai_active if a.get('calendarId')]
        scheduled_ids = set(scheduled)
        regular_ai = [a['id'] for a in ai_active if a['id'] not in scheduled_ids]

    # Demo fixture articles never consume real AI concurrency slots.
    for article_id in demo_ids:
        run(article_id)

    if not ai_active:
        return

    if queue is not None and ai_client:
        # Ensure all active AI articles in this store are registered in the durable queue.
        for a in ai_active:
            queue.enqueue(nr_id, a['id'], actor=a.get('createdBy', '') or '', priority=1 if a.get('calendarId') else 0)
        claimed = queue.claim_next(wid, limit=queue.max_concurrent)
        local_claimed = [job for job in claimed if job['newsroomId'] == nr_id]
        # Requeue any claimed jobs belonging to other newsrooms so their tick picks them up cleanly.
        for job in claimed:
            if job['newsroomId'] != nr_id:
                queue.requeue(job['id'], wid, reset_attempts=True)
        if not local_claimed:
            return
        if non_blocking:
            pool = _shared_executor(queue.max_concurrent)
            for job in local_claimed:
                fut = pool.submit(copy_context().run, run, job['articleId'], job_id=job['id'])
                fut.add_done_callback(
                    lambda f, aid=job['articleId']: (
                        logger.exception("Unhandled error in background AI worker for article %s", aid, exc_info=f.exception())
                        if not f.cancelled() and f.exception() is not None else None
                    )
                )
            return
        if len(local_claimed) > 1:
            with ThreadPoolExecutor(max_workers=min(len(local_claimed), queue.max_concurrent), thread_name_prefix='folio-ai') as workers:
                pending = [workers.submit(copy_context().run, run, job['articleId'], job_id=job['id']) for job in local_claimed]
                for result in pending:
                    result.result()
        else:
            run(local_claimed[0]['articleId'], job_id=local_claimed[0]['id'])
        return

    if len(scheduled) > 1:
        with ThreadPoolExecutor(max_workers=CALENDAR_PARALLELISM, thread_name_prefix='folio-calendar') as workers:
            pending = [workers.submit(copy_context().run, run, article_id) for article_id in scheduled]
            for result in pending:
                result.result()
    elif scheduled:
        run(scheduled[0])
    for article_id in regular_ai:
        run(article_id)


def _tick_article(store, ai_client, article_id, *, on_failure, newsroom_id, membership, ai_queue=None, worker_id=None, job_id=None):
    state = store.state
    activities = store.live_activity
    nr_id = newsroom_id or getattr(store, "newsroom_id", "default")
    with store.lock:
        original = next((a for a in state["articles"] if a["id"] == article_id), None)
        if original is None or original["status"] not in ACTIVE:
            if ai_queue and job_id and worker_id:
                ai_queue.complete(job_id, worker_id)
            return
        if article_id in activities:
            return
        if original.get("engine") == "ai" and not ai_client:
            if ai_queue and job_id and worker_id:
                ai_queue.requeue(job_id, worker_id, reset_attempts=True)
            return
        candidate = copy.deepcopy(original)
        before = copy.deepcopy(original)
        context, compaction = copy.deepcopy(model_constraints(state, original))
        calendar_owned_prompts = [
            {'id': (item.get('targetPrompt') or {}).get('id', ''),
             'text': (item.get('targetPrompt') or {}).get('text') or item.get('title', '')}
            for plan in state.get('contentCalendars', [])
            if plan.get('status') in {'draft', 'running', 'completed', 'completed_with_errors'}
            for item in plan.get('items', [])
            if item.get('status') != 'deleted' and item.get('articleId') != article_id
        ]
        input_state = {"sources": copy.deepcopy(state["sources"]),
                       "brand": copy.deepcopy(state.get("brand", {})),
                       "calendarOwnedPrompts": calendar_owned_prompts,
                       "articles": [{key: copy.deepcopy(a[key]) for key in ('id', 'title', 'excerpt', 'content', 'targetPrompts', 'requestedTopic', 'archivedAt') if key in a}
                                    for a in state['articles'] if a['id'] != article_id]}
        trace_start = len(candidate.get('trace', []))
        activities[article_id] = None

    last_db_activity_write = [0.0]

    def observe(event):
        if ai_queue and ai_queue.is_stop_requested(nr_id, article_id):
            raise ProviderError('user_stopped', 'Đã dừng theo yêu cầu. Bạn có thể chọn Viết tiếp hoặc Viết lại.')
        with store.lock:
            previous = activities.get(article_id) or {}
            if previous.get('stopRequested'):
                raise ProviderError('user_stopped', 'Đã dừng theo yêu cầu. Bạn có thể chọn Viết tiếp hoặc Viết lại.')
            preview = {'preview': previous['preview']} if 'preview' in previous else {}
            if previous.get('researchSnapshot'):
                preview['researchSnapshot'] = previous['researchSnapshot']
            if previous.get('verificationSnapshot'):
                preview['verificationSnapshot'] = previous['verificationSnapshot']
            if previous.get('agentTiming'):
                preview['agentTiming'] = previous['agentTiming']
            research_events = previous.get('researchEvents', [])
            if event.get('researchEventEntry'):
                research_events = [*research_events, copy.deepcopy(event['researchEventEntry'])]
            updated_activity = {
                **preview,
                **({'researchEvents': research_events} if research_events else {}),
                **{k: v for k, v in event.items() if k != 'researchEventEntry'},
            }
            activities[article_id] = updated_activity
        now_m = time.monotonic()
        if ai_queue and getattr(store, "managed_schema", False) and (now_m - last_db_activity_write[0] >= 0.5):
            last_db_activity_write[0] = now_m
            compact_act = {
                k: v for k, v in updated_activity.items()
                if k in ("node", "message", "at", "location", "runningNodes", "supervisorState", "stopRequested", "agentTiming")
            }
            ai_queue.upsert_live_activity(nr_id, article_id, compact_act)
            if job_id and worker_id:
                ai_queue.renew_lease(job_id, worker_id)
    started = time.monotonic()
    from backend.agent.events import bind_journal, unbind_journal
    journal = getattr(store, 'operations', None)
    binding = bind_journal(candidate, newsroom_id or getattr(store, 'newsroom_id', 'default'), journal) if journal else None
    lease_stop = threading.Event()
    lease_thread = None
    if ai_queue and job_id and worker_id:
        def _lease_heartbeat():
            interval = max(10.0, min(30.0, getattr(ai_queue, 'lease_seconds', 120.0) / 3.0))
            while not lease_stop.wait(interval):
                try:
                    ai_queue.renew_lease(job_id, worker_id)
                except Exception:
                    break
        lease_thread = threading.Thread(target=_lease_heartbeat, daemon=True, name='folio-lease')
        lease_thread.start()
    try:
        if candidate.get("engine") == "ai":
            search = None
            if newsroom_id is not None:
                from backend.mcp_gateway.workflow import newsroom_search
                search = newsroom_search(store, newsroom_id, candidate.get('createdBy'), membership)
            advance(candidate, input_state, ai_client, getattr(store, 'research_client', None),
                    observe=observe, editorial_context=context, library_search=search)
        else:
            demo_step(candidate, input_state)
    except Exception as error:
        skip_nodes = {'workflow'}
        if candidate.get('status') == 'writing' and candidate.get('stageIndex') == 0:
            # SealedDraftChecker appends background fact-check traces during writing; never mislabel a writer error as fact-check.
            skip_nodes.update({'fact-check', 'claim-extraction'})
        stage = next(
            (event['node'] for event in reversed(candidate.get('trace', [])[trace_start:])
             if event['node'] in STAGE_LABELS and event['node'] not in skip_nodes),
            'writer' if candidate.get('status') == 'writing' and candidate.get('stageIndex') == 0 else 'workflow',
        )
        detail = "Có lỗi xử lý nội bộ; hãy thử lại."
        if isinstance(error, ProviderError):
            if error.code.startswith("search_"):
                detail = "Tìm kiếm web chưa hoàn tất. Hãy thử lại hoặc chọn kho nguồn đã lưu."
            elif error.code == "provider_http":
                detail = "Dịch vụ AI tạm thời không xử lý được yêu cầu."
            elif error.code == "invalid_response":
                detail = "Dịch vụ AI trả kết quả sai định dạng."
            else:
                detail = str(error)
        failure = {
            'stage': stage,
            'code': error.code if isinstance(error, ProviderError) else 'internal_error',
            'httpStatus': error.http_status if isinstance(error, ProviderError) else None,
        }
        logger.exception(
            "Workflow failed: article_id=%s newsroom_id=%s run_id=%s stage=%s code=%s http_status=%s",
            article_id, newsroom_id or candidate.get('newsroomId'), candidate.get('runId'),
            stage, failure['code'], failure['httpStatus'],
        )
        from backend.agent.run_budget import STAGE_LIMITS
        if getattr(error, 'budget_stage', None):
            candidate['budgetStage'] = error.budget_stage
        scoped_budget = candidate.get('budgetStage') in STAGE_LIMITS
        candidate.update(status="paused_by_budget" if failure["code"] == "run_budget" and scoped_budget else "failed", lastError=workflow_failure_message(failure, detail),
                         lastFailure=failure)
        if on_failure:
            on_failure(candidate['lastFailure'])
        log(candidate, "error", candidate["lastError"], "warning")
    lease_stop.set()
    if lease_thread is not None:
        lease_thread.join(timeout=1.0)
    if binding:
        unbind_journal(binding)
    metrics = candidate.setdefault('pipelineMetrics', {'targetSeconds': 1200, 'nodes': {}})
    metrics['activeMs'] = metrics.get('activeMs', 0) + round((time.monotonic() - started) * 1000)
    if journal:
        from backend.core.operations import compact_article_diagnostics
        compact_article_diagnostics(candidate)
    with store.lock:
        live_before_pop = activities.pop(article_id, None) or {}
        remote_stop = bool(ai_queue and ai_queue.is_stop_requested(nr_id, article_id))
        if (live_before_pop.get('stopRequested') or remote_stop) and candidate.get('status') in ACTIVE:
            stage = ('research' if candidate['status'] == 'researching'
                     else {0: 'writer', 1: 'fact-check', 2: 'editor'}.get(candidate.get('stageIndex', 0), 'workflow'))
            candidate.update(
                status='failed',
                lastError='Đã dừng theo yêu cầu. Bạn có thể chọn Viết tiếp hoặc Viết lại.',
                lastFailure={'stage': stage, 'code': 'user_stopped'},
            )
            log(candidate, 'error', candidate['lastError'], 'warning')
        scheduled = bool(before.get('calendarId'))
        with store.atomic_change() if scheduled else nullcontext():
            ingested = candidate.pop('_ingestedSources', [])
            current = next(a for a in state["articles"] if a["id"] == article_id)
            if current != before:
                log(
                    current,
                    "stale-result",
                    "Bỏ kết quả vì dữ liệu đã đổi trong khi xử lý.",
                    "warning",
                )
                current.update(
                    status="review",
                    lastError="Dữ liệu thay đổi trong lúc chạy. Hãy kiểm tra và chạy lại.",
                )
                invalidate(current)
            else:
                if ingested:
                    from backend.domains.knowledge.research import upsert_sources
                    upsert_sources(state, ingested)
                current.clear()
                current.update(candidate)
            if scheduled:
                # shortcut: checkpoint per step, upgrade if the provider supports idempotent requests.
                checkpoint(state, current, ACTIVE, compaction)
            else:
                store.save()
        final_status = current.get("status")
        final_error = current.get("lastError") or ""
        if journal:
            journal.summary(current, nr_id)
    if ai_queue:
        if final_status not in ACTIVE:
            ai_queue.clear_live_activity(nr_id, article_id)
            if job_id and worker_id:
                if final_status == "failed":
                    ai_queue.fail(job_id, worker_id, final_error)
                else:
                    ai_queue.complete(job_id, worker_id)
        elif job_id and worker_id:
            ai_queue.requeue(job_id, worker_id, reset_attempts=True)
    if journal:
        journal.flush()
