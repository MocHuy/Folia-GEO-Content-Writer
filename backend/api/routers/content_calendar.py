"""Room-scoped endpoints for UC-09."""

import asyncio
import copy
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request, Response

from ...agent.content import approval_current
from ...core.runtime import ACTIVE
from ...domains.editorial.brand_memory import active_notes, update_note
from ...domains.editorial.content_calendar import (
    DEFAULT_NEXT_DAY_TIME,
    calendar_topic_choices,
    delete_calendar,
    find_calendar,
    local_now,
    replace_calendar_topic,
    save_calendar,
    start_calendar,
    stop_calendar,
    update_calendar_date,
)
from ..errors import ApiError
from .dependencies import parse_body

router = APIRouter(prefix='/api', tags=['content-calendar'])


def calendar_today():
    return datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()


def services(request):
    tenant = getattr(request.state, 'services', None)
    if tenant is None:
        raise ApiError(400, 'Chọn tòa soạn trước khi dùng lịch nội dung.')
    return tenant


def calendar_view(tenant, plan):
    result = copy.deepcopy(plan)
    state = tenant.store.state
    articles = {article['id']: article for article in state['articles']}
    for item in result['items']:
        if not item.get('plannedTime'):
            item['plannedTime'] = DEFAULT_NEXT_DAY_TIME
        article = articles.get(item['articleId'])
        if article is None:
            continue
        if approval_current(article):
            item['status'] = 'approved'
        elif article.get('n5ApprovalId'):
            try:
                tenant.n5.approved(article, state['brand'])
            except ApiError as error:
                if error.status != 409:
                    raise
            else:
                item['status'] = 'approved'
    return result


@router.get('/content-calendars')
def list_calendars(request: Request):
    tenant = services(request)
    with tenant.store.lock:
        return [calendar_view(tenant, plan) for plan in tenant.store.state.get('contentCalendars', [])]


@router.post('/content-calendars', status_code=201)
async def create_calendar(request: Request):
    store = services(request).store
    body = await parse_body(request)
    today = calendar_today()
    return await asyncio.to_thread(
        save_calendar,
        store,
        body,
        request.state.user['username'],
        not_before=today,
        now_local=local_now(today),
    )


@router.get('/content-calendars/{calendar_id}')
def calendar_detail(calendar_id: str, request: Request):
    tenant = services(request)
    with tenant.store.lock:
        return calendar_view(tenant, find_calendar(tenant.store.state, calendar_id))


@router.patch('/content-calendars/{calendar_id}')
async def change_calendar_date(calendar_id: str, request: Request):
    store = services(request).store
    body = await parse_body(request)
    today = calendar_today()
    return await asyncio.to_thread(
        update_calendar_date,
        store,
        calendar_id,
        body,
        not_before=today,
        now_local=local_now(today),
    )


@router.get('/content-calendars/{calendar_id}/topics')
def calendar_topics(calendar_id: str, request: Request):
    return calendar_topic_choices(services(request).store, calendar_id)


@router.patch('/content-calendars/{calendar_id}/items/{article_id}/topic')
async def change_calendar_topic(calendar_id: str, article_id: str, request: Request):
    store = services(request).store
    body = await parse_body(request)
    return await asyncio.to_thread(replace_calendar_topic, store, calendar_id, article_id, body.get('promptId'))


@router.post('/content-calendars/{calendar_id}/start', status_code=202)
def run_calendar(calendar_id: str, request: Request):
    tenant = services(request)
    return start_calendar(tenant.store, calendar_id, request.state.user['username'], tenant.ai_client, not_before=calendar_today())


@router.post('/content-calendars/{calendar_id}/stop')
def stop_calendar_route(calendar_id: str, request: Request):
    tenant = services(request)
    plan = stop_calendar(tenant.store, calendar_id, ACTIVE)
    with tenant.store.lock:
        return calendar_view(tenant, plan)


@router.delete('/content-calendars/{calendar_id}')
def delete_calendar_route(calendar_id: str, request: Request):
    tenant = services(request)
    return delete_calendar(tenant.store, calendar_id, ACTIVE)


@router.get('/brand-memory')
def list_memory(request: Request):
    store = services(request).store
    with store.lock:
        return copy.deepcopy(active_notes(store.state))


@router.post('/brand-memory', status_code=201)
async def create_memory(request: Request):
    store = services(request).store
    body = await parse_body(request)
    return await asyncio.to_thread(update_note, store, None, body.get('text'))


@router.put('/brand-memory/{note_id}')
async def edit_memory(note_id: str, request: Request):
    store = services(request).store
    body = await parse_body(request)
    return await asyncio.to_thread(update_note, store, note_id, body.get('text'))


@router.delete('/brand-memory/{note_id}', status_code=204)
def delete_memory(note_id: str, request: Request):
    update_note(services(request).store, note_id, delete=True)
    return Response(status_code=204)
