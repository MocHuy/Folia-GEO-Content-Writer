"""One-process workflow ticking with an optimistic stale-result check."""

import copy
from contextlib import nullcontext

from .agent.content import invalidate
from .agent.workflow import advance, log
from .store import demo_step
from .provider import ProviderError
from .domains.editorial.content_calendar import checkpoint, model_constraints

ACTIVE = {"researching", "writing", "checking"}


def tick(store, ai_client, *, on_failure=None, newsroom_id=None, membership=None):
    state = store.state
    with store.lock:
        if not hasattr(store, 'live_activity'):
            store.live_activity = {}
        activities = store.live_activity
        article_ids = [
            article["id"]
            for article in state["articles"]
            if article["status"] in ACTIVE
        ]
    for article_id in article_ids:
        with store.lock:
            original = next(a for a in state["articles"] if a["id"] == article_id)
            if original["status"] not in ACTIVE:
                continue
            if article_id in activities:
                continue
            if original.get("engine") == "ai" and not ai_client:
                continue
            candidate = copy.deepcopy(original)
            before = copy.deepcopy(original)
            context, compaction = model_constraints(state, original)
            input_state = {"sources": copy.deepcopy(state["sources"]),
                           "articles": [{key: copy.deepcopy(a[key]) for key in ('id', 'title', 'excerpt', 'content')}
                                        for a in state['articles'] if a['id'] != article_id]}
            trace_start = len(candidate.get('trace', []))
            activities[article_id] = None

        def observe(event):
            with store.lock:
                previous = activities.get(article_id) or {}
                preview = {'preview': previous['preview']} if 'preview' in previous else {}
                activities[article_id] = {**preview, **event}
        try:
            if candidate.get("engine") == "ai":
                search = None
                if newsroom_id is not None:
                    from .mcp_gateway.workflow import newsroom_search
                    search = newsroom_search(store, newsroom_id, candidate.get('createdBy'), membership)
                advance(candidate, input_state, ai_client, getattr(store, 'research_client', None),
                        observe=observe, editorial_context=context, library_search=search)
            else:
                demo_step(candidate, input_state)
        except Exception as error:
            stage = next(
                (event['node'] for event in reversed(candidate.get('trace', [])[trace_start:])
                 if event['node'] in {'outline', 'writer', 'editor', 'claim-extraction', 'fact-check', 'kb-search', 'web-search', 'research-query', 'research'}),
                'workflow',
            )
            stage_label = {
                'outline': 'Lập dàn ý', 'writer': 'Viết bài',
                'claim-extraction': 'Tách khẳng định', 'fact-check': 'Đối chiếu bằng chứng',
                'kb-search': 'Tìm nguồn', 'workflow': 'Xử lý bài',
                'web-search': 'Tìm nguồn web', 'research': 'Nghiên cứu nguồn',
                'research-query': 'Mở rộng từ khóa nghiên cứu',
                'editor': 'Biên tập toàn bài',
            }[stage]
            detail = "Có lỗi xử lý nội bộ; hãy thử lại."
            if isinstance(error, ProviderError):
                if error.code.startswith("search_"):
                    detail = "Tìm kiếm web chưa hoàn tất. Hãy thử lại hoặc chọn kho nguồn đã lưu."
                elif error.code.startswith("timeout") or error.code == "connection":
                    detail = "Dịch vụ AI phản hồi chậm hoặc chưa kết nối được. Hãy thử lại."
                elif error.code == "provider_http":
                    detail = "Dịch vụ AI tạm thời không xử lý được yêu cầu."
                elif error.code == "invalid_response":
                    detail = "Dịch vụ AI trả kết quả sai định dạng."
                else:
                    detail = str(error)
            candidate.update(
                status="failed",
                lastError=f'{stage_label}: {detail}',
                lastFailure={
                    'stage': stage,
                    'code': error.code if isinstance(error, ProviderError) else 'internal_error',
                    'httpStatus': error.http_status if isinstance(error, ProviderError) else None,
                },
            )
            if on_failure:
                on_failure(candidate['lastFailure'])
            log(candidate, "error", candidate["lastError"], "warning")
        with store.lock:
            activities.pop(article_id, None)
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
                        from .research import upsert_sources
                        upsert_sources(state, ingested)
                    current.clear()
                    current.update(candidate)
                if scheduled:
                    # shortcut: checkpoint per step, upgrade if the provider supports idempotent requests.
                    checkpoint(state, current, ACTIVE, compaction)
                else:
                    store.save()
