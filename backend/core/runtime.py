"""One-process workflow ticking with an optimistic stale-result check."""

import copy
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context
from functools import partial

from backend.agent.content import invalidate
from backend.agent.workflow import advance, log
from backend.core.fixtures import demo_step
from backend.contracts.llm_contracts import ProviderError
from backend.domains.editorial.content_calendar import CALENDAR_PARALLELISM, checkpoint, model_constraints
from backend.core.workflow_failures import STAGE_LABELS, workflow_failure_message

ACTIVE = {"researching", "writing", "checking"}
logger = logging.getLogger(__name__)


def tick(store, ai_client, *, on_failure=None, newsroom_id=None, membership=None):
    run = partial(_tick_article, store, ai_client, on_failure=on_failure,
                  newsroom_id=newsroom_id, membership=membership)
    with store.lock:
        if not hasattr(store, 'live_activity'):
            store.live_activity = {}
        active = [article for article in store.state["articles"] if article["status"] in ACTIVE]
        scheduled = [a['id'] for a in active if a.get('calendarId') and a.get('engine') == 'ai']
        scheduled_ids = set(scheduled)
        regular = [a['id'] for a in active if a['id'] not in scheduled_ids]
    if len(scheduled) > 1:
        with ThreadPoolExecutor(max_workers=CALENDAR_PARALLELISM, thread_name_prefix='folio-calendar') as workers:
            pending = [workers.submit(copy_context().run, run, article_id) for article_id in scheduled]
            for result in pending:
                result.result()
    elif scheduled:
        run(scheduled[0])
    for article_id in regular:
        run(article_id)


def _tick_article(store, ai_client, article_id, *, on_failure, newsroom_id, membership):
    state = store.state
    activities = store.live_activity
    with store.lock:
        original = next((a for a in state["articles"] if a["id"] == article_id), None)
        if original is None or original["status"] not in ACTIVE:
            return
        if article_id in activities:
            return
        if original.get("engine") == "ai" and not ai_client:
            return
        candidate = copy.deepcopy(original)
        before = copy.deepcopy(original)
        context, compaction = copy.deepcopy(model_constraints(state, original))
        input_state = {"sources": copy.deepcopy(state["sources"]),
                       "brand": copy.deepcopy(state.get("brand", {})),
                       "articles": [{key: copy.deepcopy(a[key]) for key in ('id', 'title', 'excerpt', 'content')}
                                    for a in state['articles'] if a['id'] != article_id]}
        trace_start = len(candidate.get('trace', []))
        activities[article_id] = None

    def observe(event):
        with store.lock:
            previous = activities.get(article_id) or {}
            if previous.get('stopRequested'):
                raise ProviderError('user_stopped', 'Đã dừng theo yêu cầu. Bạn có thể chọn Viết tiếp hoặc Viết lại.')
            preview = {'preview': previous['preview']} if 'preview' in previous else {}
            if previous.get('researchSnapshot'):
                preview['researchSnapshot'] = previous['researchSnapshot']
            if previous.get('verificationSnapshot'):
                preview['verificationSnapshot'] = previous['verificationSnapshot']
            research_events = previous.get('researchEvents', [])
            if event.get('researchEventEntry'):
                research_events = [*research_events, copy.deepcopy(event['researchEventEntry'])]
            activities[article_id] = {**preview,
                **({'researchEvents': research_events} if research_events else {}),
                **{k: v for k, v in event.items() if k != 'researchEventEntry'}}
    started = time.monotonic()
    from backend.agent.events import bind_journal, unbind_journal
    journal = getattr(store, 'operations', None)
    binding = bind_journal(candidate, newsroom_id or getattr(store, 'newsroom_id', 'default'), journal) if journal else None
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
        stage = next(
            (event['node'] for event in reversed(candidate.get('trace', [])[trace_start:])
             if event['node'] in STAGE_LABELS and event['node'] != 'workflow'),
            'workflow',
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
    if binding:
        unbind_journal(binding)
    metrics = candidate.setdefault('pipelineMetrics', {'targetSeconds': 1200, 'nodes': {}})
    metrics['activeMs'] = metrics.get('activeMs', 0) + round((time.monotonic() - started) * 1000)
    if journal:
        from backend.core.operations import compact_article_diagnostics
        compact_article_diagnostics(candidate)
    with store.lock:
        live_before_pop = activities.pop(article_id, None) or {}
        if live_before_pop.get('stopRequested') and candidate.get('status') in ACTIVE:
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
        if journal:
            journal.summary(current, newsroom_id or getattr(store, 'newsroom_id', 'default'))
    if journal:
        journal.flush()
