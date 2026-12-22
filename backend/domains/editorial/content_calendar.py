"""Plan and checkpoint newsroom work without taking over article approval."""

import copy
import json
import os
import re
from datetime import date, datetime, timedelta
from itertools import zip_longest
from uuid import uuid4
from zoneinfo import ZoneInfo

from ...agent.events import log
from ...api.errors import ApiError, text
from backend.domains.brand.prompt_generation import normalized
from ...shared.crypto_utils import now
from .brand_memory import active_notes

ARTICLE_COUNT = 8
CALENDAR_PARALLELISM = 3


def configured_calendar_parallelism() -> int:
    raw = os.environ.get('FOLIA_CALENDAR_PARALLELISM', '').strip()
    if raw:
        try:
            return max(1, min(16, int(raw)))
        except ValueError:
            pass
    return CALENDAR_PARALLELISM
HISTORY_CHAR_LIMIT = 4000
DEFAULT_NEXT_DAY_TIME = '00:00'
FIRST_DAY_LEAD_HOURS = 5
TIME_RE = re.compile(r'^([01]\d|2[0-3]):([0-5]\d)$')
FINISHED = {'review', 'approved', 'failed', 'deleted', 'cancelled'}
ARTICLE_STATES = {'writing': 'drafting', 'checking': 'drafting', 'published': 'approved'}
SUMMARY_FIELDS = {'goal', 'constraints', 'completedSteps', 'currentState', 'risksAndNextActions'}


def local_now(today_override=None):
    current = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    if today_override is not None and current.date() != today_override:
        return current.replace(year=today_override.year, month=today_override.month, day=today_override.day)
    return current


def validate_planned_time(raw_time, label='Giờ đăng dự kiến'):
    if not isinstance(raw_time, str) or not TIME_RE.fullmatch(raw_time.strip()):
        raise ApiError(422, f'{label} phải có định dạng HH:MM (00:00 đến 23:59).')
    return raw_time.strip()


def default_planned_time(planned_date, now_local=None, *, default_later=DEFAULT_NEXT_DAY_TIME):
    current = now_local or local_now()
    if planned_date == current.date():
        target = current + timedelta(hours=FIRST_DAY_LEAD_HOURS)
        if target.date() == planned_date:
            return f'{target.hour:02d}:{target.minute:02d}'
        return '23:59'
    return default_later


def calendar_candidates(prompt_set):
    groups = {}
    for prompt in prompt_set['prompts']:
        groups.setdefault(prompt['topic'], []).append(prompt)
    keywords, titles = set(), set()
    for batch in zip_longest(*groups.values()):
        for prompt in filter(None, batch):
            title = prompt['text'].strip()[:180]
            title_key = normalized(title).strip('?.! ')
            if len(title) < 8 or title_key in titles:
                continue
            choices = [*prompt['keywords'], title[:120].rstrip('?.! ')]
            keyword = next((value.strip() for value in choices
                            if 2 <= len(value.strip()) <= 120 and normalized(value) not in keywords), None)
            if keyword is None:
                continue
            titles.add(title_key)
            keywords.add(normalized(keyword))
            yield {'title': title, 'topic': prompt['topic'], 'keyword': keyword,
                   'intent': prompt['intent'], 'targetPrompt': {'id': prompt['id'], 'text': title}}


def calendar_item(candidate, planned_date, week, *, planned_time=DEFAULT_NEXT_DAY_TIME):
    return {**candidate, 'articleId': str(uuid4()), 'week': week,
            'plannedFor': planned_date.isoformat(), 'plannedTime': planned_time,
            'status': 'todo', 'checkpoint': None}


def link_calendar_items(items):
    for item in items:
        neighbors = sorted((other for other in items if other is not item),
                           key=lambda other: other['topic'] != item['topic'])
        item['internalLinks'] = [other['articleId'] for other in neighbors[:2]]


def plan_calendar(prompt_set, start_date, *, first_time=None, default_time=DEFAULT_NEXT_DAY_TIME, now_local=None):
    from itertools import islice
    items = []
    for index, candidate in enumerate(islice(calendar_candidates(prompt_set), ARTICLE_COUNT)):
        week, position = divmod(index, 2)
        slot_date = start_date + timedelta(days=7 * week + 2 * position)
        if index == 0 and first_time is not None:
            slot_time = first_time
        else:
            slot_time = default_planned_time(slot_date, now_local, default_later=default_time)
        items.append(calendar_item(candidate, slot_date, week + 1, planned_time=slot_time))
    if len(items) != ARTICLE_COUNT:
        raise ApiError(422, 'Bộ prompt cần đủ 8 chủ đề bài viết với từ khóa chính khác nhau.')
    link_calendar_items(items)
    return items


def require_calendar_date(day, not_before):
    if not_before is not None and day < not_before:
        raise ApiError(422, 'Không thể chọn ngày đã qua. Hãy chọn từ hôm nay trở đi.')


def save_calendar(store, body, username, *, not_before=None, now_local=None):
    key = text(body.get('promptSetKey'), 'Bộ prompt UC-01', 1, 80)
    try:
        raw_date = body.get('startDate')
        start_date = date.fromisoformat(raw_date)
        if start_date.isoformat() != raw_date:
            raise ValueError()
        end_date = start_date + timedelta(days=27)
    except (ValueError, TypeError, OverflowError):
        raise ApiError(400, 'Ngày bắt đầu phải có định dạng YYYY-MM-DD.') from None
    require_calendar_date(start_date, not_before)
    engine = body.get('engine', 'ai')
    if engine not in ('ai', 'demo'):
        raise ApiError(400, 'Chế độ tạo bài không hợp lệ.')
    first_time = validate_planned_time(body['firstPublishTime'], 'Giờ đăng bài đầu tiên') if body.get('firstPublishTime') else None
    default_time = validate_planned_time(body['defaultPublishTime'], 'Giờ đăng mặc định') if body.get('defaultPublishTime') else DEFAULT_NEXT_DAY_TIME
    effective_now = now_local or local_now(not_before)
    with store.atomic_change() as db:
        raw = db.execute('SELECT data FROM b04_inputs WHERE key=?', (key,)).fetchone()
        if raw is None:
            raise ApiError(404, 'Chưa có bộ prompt UC-01 này trong tòa soạn.')
        source = json.loads(raw[0])
        plans = store.state.setdefault('contentCalendars', [])
        plan = next((p for p in plans
                     if p.get('status') in {'planned', 'running'}
                     and p.get('origin') != 'manual'
                     and (p['promptSetKey'], p['startDate'], p['engine']) == (key, start_date.isoformat(), engine)), None)
        if plan is None:
            plan = {
                'id': uuid4().hex, 'promptSetKey': key, 'promptSetOrigin': source['origin'],
                'engine': engine, 'createdBy': username, 'startDate': start_date.isoformat(),
                'endDate': end_date.isoformat(), 'status': 'planned', 'events': [],
                'defaultPublishTime': default_time,
                'items': plan_calendar(
                    source['prompt_set'],
                    start_date,
                    first_time=first_time,
                    default_time=default_time,
                    now_local=effective_now,
                ),
            }
            record(plan, 'planned')
            plans.append(plan)
        return copy.deepcopy(plan)


def find_calendar(state, calendar_id):
    calendar = next((p for p in state.get('contentCalendars', []) if p['id'] == calendar_id), None)
    if calendar is None:
        raise ApiError(404, 'Không tìm thấy lịch nội dung.')
    return calendar


def shift_calendar_window(state, plan, start_date, *, now_local=None):
    try:
        end_date = start_date + timedelta(days=27)
    except OverflowError:
        raise ApiError(422, 'Ngày bắt đầu không hợp lệ cho lịch bốn tuần.') from None
    start_value = start_date.isoformat()
    if any(other is not plan and other.get('status') in {'planned', 'running'}
           and other.get('origin') != 'manual'
           and other['startDate'] == start_value
           and other['promptSetKey'] == plan['promptSetKey'] and other['engine'] == plan['engine']
           for other in state.get('contentCalendars', [])):
        raise ApiError(409, 'Đã có lịch cùng bộ câu hỏi bắt đầu vào ngày này.')
    previous_start = date.fromisoformat(plan['startDate'])
    dates = [start_date + (date.fromisoformat(item['plannedFor']) - previous_start) for item in plan['items']]
    plan.update(startDate=start_value, endDate=end_date.isoformat())
    default_later = plan.get('defaultPublishTime') or DEFAULT_NEXT_DAY_TIME
    for idx, (item, day) in enumerate(zip(plan['items'], dates)):
        item['plannedFor'] = day.isoformat()
        if idx == 0 and now_local is not None:
            if day == now_local.date() and (item.get('plannedTime') in (None, DEFAULT_NEXT_DAY_TIME)):
                item['plannedTime'] = default_planned_time(day, now_local, default_later=default_later)
        elif not item.get('plannedTime'):
            item['plannedTime'] = default_later


def update_calendar_date(store, calendar_id, body, *, not_before=None, now_local=None):
    shifts_window = 'startDate' in body
    time_only = ('plannedTime' in body and 'plannedFor' not in body and not shifts_window)
    if shifts_window and ('plannedFor' in body or 'articleId' in body):
        raise ApiError(422, 'Chỉ chọn một thao tác đổi ngày mỗi lần.')
    planned_time = validate_planned_time(body['plannedTime']) if 'plannedTime' in body and body['plannedTime'] is not None else None
    effective_now = now_local or local_now(not_before)
    if time_only:
        article_id = body.get('articleId')
        if not article_id or planned_time is None:
            raise ApiError(422, 'Cần chọn bài viết và giờ đăng hợp lệ.')
        with store.atomic_change():
            plan = find_calendar(store.state, calendar_id)
            if plan['status'] != 'planned':
                raise ApiError(409, 'Chỉ sửa giờ dự kiến của lịch nháp trước khi bắt đầu tạo bài.')
            item = next((entry for entry in plan['items'] if entry['articleId'] == article_id), None)
            if item is None:
                raise ApiError(404, 'Không tìm thấy bài trong lịch này.')
            item['plannedTime'] = planned_time
            return copy.deepcopy(plan)
    raw_date = body.get('startDate' if shifts_window else 'plannedFor')
    try:
        day = date.fromisoformat(raw_date)
        if day.isoformat() != raw_date:
            raise ValueError()
    except (TypeError, ValueError):
        raise ApiError(422, 'Ngày phải có định dạng YYYY-MM-DD.') from None
    with store.atomic_change() as db:
        plan = find_calendar(store.state, calendar_id)
        if plan['status'] != 'planned':
            raise ApiError(409, 'Chỉ sửa ngày trước khi bắt đầu tạo bài.')
        require_calendar_date(day, not_before)
        if shifts_window:
            shift_calendar_window(store.state, plan, day, now_local=effective_now)
            return copy.deepcopy(plan)
        offset = (day - date.fromisoformat(plan['startDate'])).days
        if not 0 <= offset < 28:
            raise ApiError(422, 'Chọn ngày trong bốn tuần của lịch.')
        week = offset // 7 + 1
        article_id = body.get('articleId')
        item = next((entry for entry in plan['items'] if entry['articleId'] == article_id), None)
        if article_id is not None and item is None:
            raise ApiError(404, 'Không tìm thấy bài trong lịch này.')
        if item is not None and item['week'] != week:
            raise ApiError(422, 'Chỉ có thể chuyển bài sang ngày khác trong cùng tuần.')
        if any(entry is not item and entry['plannedFor'] == raw_date for entry in plan['items']):
            raise ApiError(409, 'Ngày này đã có bài. Hãy chọn một ngày trống.')
        default_later = plan.get('defaultPublishTime') or DEFAULT_NEXT_DAY_TIME
        if item is not None:
            item['plannedFor'] = raw_date
            if planned_time is not None:
                item['plannedTime'] = planned_time
            elif day == effective_now.date() and item.get('plannedTime') in (None, DEFAULT_NEXT_DAY_TIME):
                item['plannedTime'] = default_planned_time(day, effective_now, default_later=default_later)
        else:
            source = db.execute('SELECT data FROM b04_inputs WHERE key=?', (plan['promptSetKey'],)).fetchone()
            if source is None:
                raise ApiError(409, 'Bộ câu hỏi của lịch không còn sẵn để thêm bài.')
            used_prompts = {entry['targetPrompt']['id'] for entry in plan['items']}
            used_keywords = {normalized(entry['keyword']) for entry in plan['items']}
            candidate = next((c for c in calendar_candidates(json.loads(source[0])['prompt_set'])
                              if c['targetPrompt']['id'] not in used_prompts
                              and normalized(c['keyword']) not in used_keywords), None)
            if candidate is None:
                raise ApiError(422, 'Bộ câu hỏi không còn chủ đề có từ khóa riêng để thêm ngày.')
            slot_time = planned_time or default_planned_time(day, effective_now, default_later=default_later)
            plan['items'].append(calendar_item(candidate, day, week, planned_time=slot_time))
        plan['items'].sort(key=lambda entry: entry['plannedFor'])
        if item is None:
            link_calendar_items(plan['items'])
        return copy.deepcopy(plan)


def calendar_topic_choices(store, calendar_id):
    with store.lock, store.connect() as db:
        plan = find_calendar(store.state, calendar_id)
        if plan['status'] != 'planned':
            return []
        source = db.execute('SELECT data FROM b04_inputs WHERE key=?', (plan['promptSetKey'],)).fetchone()
        if source is None:
            return []
        return list(calendar_candidates(json.loads(source[0])['prompt_set']))


def replace_calendar_topic(store, calendar_id, article_id, prompt_id):
    if not isinstance(prompt_id, str) or not prompt_id.strip():
        raise ApiError(422, 'Hãy chọn một câu hỏi để đổi chủ đề.')
    with store.atomic_change() as db:
        plan = find_calendar(store.state, calendar_id)
        if plan['status'] != 'planned':
            raise ApiError(409, 'Chỉ đổi được chủ đề trước khi bắt đầu tạo bài.')
        item = next((entry for entry in plan['items'] if entry['articleId'] == article_id), None)
        if item is None:
            raise ApiError(404, 'Không tìm thấy bài trong lịch.')
        source = db.execute('SELECT data FROM b04_inputs WHERE key=?', (plan['promptSetKey'],)).fetchone()
        if source is None:
            raise ApiError(409, 'Bộ câu hỏi của lịch không còn sẵn để đổi chủ đề.')
        replacement = next((candidate for candidate in calendar_candidates(json.loads(source[0])['prompt_set'])
                            if candidate['targetPrompt']['id'] == prompt_id), None)
        if replacement is None:
            raise ApiError(422, 'Câu hỏi đã chọn không thuộc bộ câu hỏi của lịch.')
        if any(other is not item and (other['targetPrompt']['id'] == prompt_id
                                     or normalized(other['keyword']) == normalized(replacement['keyword']))
               for other in plan['items']):
            raise ApiError(409, 'Chủ đề hoặc từ khóa này đã được dùng trong lịch.')
        item.update(replacement)
        link_calendar_items(plan['items'])
        record(plan, 'topic-changed')
        return copy.deepcopy(plan)


def record(plan, status, item=None):
    event = {'at': now(), 'status': status}
    if item is not None:
        event.update(articleId=item['articleId'], **item['checkpoint'])
    plan['events'].append(event)


def start_calendar(store, calendar_id, username, ai_client, *, not_before=None):
    with store.atomic_change():
        plan = find_calendar(store.state, calendar_id)
        if plan['status'] == 'planned':
            if not_before is not None and any(date.fromisoformat(item['plannedFor']) < not_before for item in plan['items']):
                raise ApiError(422, 'Lịch có ngày đã qua. Hãy đổi ngày bắt đầu hoặc dời các ngày đã qua trước khi tạo bài.')
            if plan['engine'] == 'ai':
                if not ai_client:
                    raise ApiError(503, 'Chưa cấu hình AI để chạy lịch.')
                search = getattr(store, 'research_client', None)
                if not search or not search.status()['configured']:
                    raise ApiError(503, 'Tìm kiếm web chưa khả dụng. Hãy kiểm tra cấu hình tìm kiếm trước khi chạy lịch.')
            if any(p['status'] == 'running' for p in store.state['contentCalendars']):
                raise ApiError(409, 'Tòa soạn đang chạy một lịch nội dung.')
            plan.update(status='running', startedBy=username)
            record(plan, 'running')
        return copy.deepcopy(plan)


def cancel_calendar(store, calendar_id, active_statuses):
    """Stop a running plan at rest, preserving saved article content and history."""
    with store.atomic_change():
        plan = find_calendar(store.state, calendar_id)
        if plan['status'] != 'running':
            return copy.deepcopy(plan)
        if getattr(store, 'live_activity', None):
            raise ApiError(409, 'Đợi tác vụ đang xử lý dừng trước khi hủy lịch.')
        plan['status'] = 'cancelled'
        articles = {article['id']: article for article in store.state['articles']
                    if article.get('calendarId') == calendar_id}
        for item in plan['items']:
            article = articles.get(item['articleId'])
            was_active = bool(article and article['status'] in active_statuses)
            if was_active:
                article.update(status='failed', lastError='Đã dừng lịch nội dung theo yêu cầu.',
                               lastFailure={'stage': 'workflow', 'code': 'user_stopped'})
                log(article, 'error', article['lastError'], 'warning')
            if item['status'] not in FINISHED or was_active:
                item['status'] = 'cancelled'
        record(plan, 'cancelled')
        return copy.deepcopy(plan)


def stop_calendar(store, calendar_id, active_statuses):
    """Stop all running and queued articles in a calendar immediately."""
    ai_queue = getattr(store, 'ai_queue', None)
    nr_id = getattr(store, 'newsroom_id', 'default')
    live_map = getattr(store, 'live_activity', None)
    with store.atomic_change():
        plan = find_calendar(store.state, calendar_id)
        item_ids = {item['articleId'] for item in plan.get('items', [])}
        articles = {
            article['id']: article
            for article in store.state['articles']
            if article.get('calendarId') == calendar_id or article['id'] in item_ids
        }
        plan['status'] = 'cancelled'
        for item in plan.get('items', []):
            if item.get('status') == 'deleted':
                continue
            article = articles.get(item['articleId'])
            was_active = bool(
                article and (
                    article.get('status') in active_statuses
                    or (isinstance(live_map, dict) and article['id'] in live_map)
                )
            )
            if was_active and article is not None:
                stage = (
                    'research' if article.get('status') == 'researching'
                    else {0: 'writer', 1: 'fact-check', 2: 'editor'}.get(article.get('stageIndex', 0), 'workflow')
                )
                if ai_queue is not None:
                    ai_queue.cancel(nr_id, article['id'])
                    ai_queue.request_stop(nr_id, article['id'])
                if isinstance(live_map, dict) and article['id'] in live_map:
                    live = live_map.get(article['id']) or {}
                    live_map[article['id']] = {
                        **live,
                        'stopRequested': True,
                        'message': 'Đang dừng lịch nội dung theo yêu cầu.',
                    }
                article.update(
                    status='failed',
                    lastError='Đã dừng lịch nội dung theo yêu cầu.',
                    lastFailure={'stage': stage, 'code': 'user_stopped'},
                    updatedAt=now(),
                )
                log(article, 'error', article['lastError'], 'warning')
            if item.get('status') not in FINISHED or was_active:
                item['status'] = 'cancelled'
        record(plan, 'cancelled')
        return copy.deepcopy(plan)


def delete_calendar(store, calendar_id, active_statuses):
    """Delete a stopped/completed calendar and clear calendar links on its articles."""
    live_map = getattr(store, 'live_activity', None)
    with store.atomic_change():
        plan = find_calendar(store.state, calendar_id)
        active_items = [item for item in plan.get('items', []) if item.get('status') != 'deleted']
        item_ids = {item['articleId'] for item in active_items}
        has_live_article = any(
            (article.get('calendarId') == calendar_id or article['id'] in item_ids)
            and (
                article.get('status') in active_statuses
                or (isinstance(live_map, dict) and article['id'] in live_map)
            )
            for article in store.state['articles']
        )
        has_running_slots = (
            plan.get('status') == 'running'
            or any(item.get('status') in {'todo', 'researching', 'drafting'} for item in active_items)
        )
        if has_live_article or has_running_slots:
            raise ApiError(409, 'Hãy dừng toàn bộ bài trong lịch trước khi xóa lịch.')
        store.state['contentCalendars'] = [
            existing for existing in store.state.get('contentCalendars', [])
            if existing['id'] != calendar_id
        ]
        for article in store.state['articles']:
            if article.get('calendarId') == calendar_id:
                article.pop('calendarId', None)
            sched = article.get('scheduledPublish')
            if isinstance(sched, dict) and sched.get('calendarId') == calendar_id:
                article.pop('scheduledPublish', None)
        return {'ok': True, 'deletedId': calendar_id}


def queue_next(store, articles, ai_client, active_statuses):
    with store.lock:
        plan = next((p for p in store.state.get('contentCalendars', [])
                     if p['status'] == 'running' and p.get('origin') != 'manual'), None)
        if plan is None:
            return
        existing_ids = {a['id'] for a in store.state['articles']}
        active = [a for a in store.state['articles'] if a['status'] in active_statuses]
        active_ids = {a['id'] for a in active if a.get('calendarId') == plan['id']}
        active_ids.update(i['articleId'] for i in plan['items'] if i['status'] not in FINISHED | {'todo'})
        from ...api.articles import configured_max_active_articles
        uses_ai = plan['engine'] == 'ai'
        limit = configured_calendar_parallelism() if uses_ai else 1
        max_active = configured_max_active_articles()
        capacity = min(limit - len(active_ids), max_active - len(active))
        if capacity <= 0:
            return
        queue = [i for i in plan['items'] if i['status'] == 'todo' and i['articleId'] not in existing_ids][:capacity]
        model = getattr(ai_client, 'model', None)
        if not queue or (uses_ai and not model):
            return
        for item in queue:
            try:
                with store.atomic_change():
                    article = articles.prepare({
                        'title': item['title'], 'keyword': item['keyword'], 'intent': item['intent'],
                        'targetPrompts': [item['targetPrompt']], 'engine': plan['engine'],
                        'researchMode': 'web' if uses_ai else 'library',
                    }, {'model': model, 'models': getattr(ai_client, 'models', [model])},
                        {'username': plan['startedBy']}, article_id=item['articleId'])
                    article['calendarId'] = plan['id']
                    if item.get('plannedFor'):
                        article['scheduledPublish'] = {
                            'plannedFor': item['plannedFor'],
                            'plannedTime': item.get('plannedTime') or DEFAULT_NEXT_DAY_TIME,
                            'calendarId': plan['id'],
                            'autoPublishOnApprove': bool(item.get('autoPublishOnApprove', True)),
                        }
                    store.state['articles'].insert(0, article)
                    checkpoint(store.state, article, active_statuses)
            except ApiError:
                # Per-user/concurrency quota reached for remaining items in this tick; keep items already queued.
                break


def _calendar_status_for_article(article, active_statuses):
    raw = article.get('status', 'draft')
    if raw in active_statuses:
        return ARTICLE_STATES.get(raw, raw)
    if raw == 'published':
        return 'approved'
    if raw == 'review':
        return 'review'
    if raw in {'failed', 'rejected', 'paused_by_budget', 'failed_budget'}:
        return 'failed'
    return 'review'


def _article_as_calendar_item(article, planned_date, planned_time, week, active_statuses, auto_publish):
    prompts = article.get('targetPrompts') or []
    first_prompt = prompts[0] if prompts else {'id': f"article-{article['id'][:8]}", 'text': article.get('title', '')}
    return {
        'articleId': article['id'],
        'title': article.get('title', ''),
        'topic': article.get('topic') or article.get('keyword') or article.get('title', ''),
        'keyword': article.get('keyword') or article.get('title', ''),
        'intent': article.get('intent') or 'informational',
        'targetPrompt': {
            'id': first_prompt.get('id') or f"article-{article['id'][:8]}",
            'text': first_prompt.get('text') or article.get('title', ''),
        },
        'week': week,
        'plannedFor': planned_date.isoformat(),
        'plannedTime': planned_time,
        'autoPublishOnApprove': auto_publish,
        'status': _calendar_status_for_article(article, active_statuses),
        'checkpoint': {
            'stageIndex': article.get('stageIndex', -1),
            'progress': article.get('progress', 0),
            'runCallCount': article.get('runCallCount', 0),
        },
        'internalLinks': [],
    }


def schedule_article(store, article_id, body, username, active_statuses, *, not_before=None, now_local=None):
    """Attach an existing article to an existing calendar, a new calendar, or clear its schedule."""
    mode = body.get('mode')
    if mode not in ('existing', 'new', 'clear'):
        raise ApiError(400, 'Chế độ lập lịch bài viết phải là existing, new hoặc clear.')
    effective_now = now_local or local_now(not_before)
    today = not_before or effective_now.date()
    auto_publish = bool(body.get('autoPublishOnApprove', True))

    with store.atomic_change():
        article = next((a for a in store.state['articles'] if a['id'] == article_id), None)
        if article is None:
            raise ApiError(404, 'Không tìm thấy bài viết.')
        if article.get('archivedAt'):
            raise ApiError(409, 'Bỏ lưu trữ bài viết trước khi thay đổi lịch đăng.')
        plans = store.state.setdefault('contentCalendars', [])

        def detach_from_other_plans(keep_plan_id=None):
            for other in plans:
                if other['id'] == keep_plan_id:
                    continue
                before_len = len(other.get('items', []))
                if not before_len:
                    continue
                if any(entry['articleId'] == article_id for entry in other['items']):
                    if other.get('origin') == 'manual':
                        other['items'] = [entry for entry in other['items'] if entry['articleId'] != article_id]
                        if not other['items']:
                            other['status'] = 'cancelled'
                    else:
                        for entry in other['items']:
                            if entry['articleId'] == article_id:
                                entry['status'] = 'deleted'
                                entry['checkpoint'] = {}
                    finish_calendar(other, store.state)

        if mode == 'clear':
            detach_from_other_plans(keep_plan_id=None)
            article.pop('scheduledPublish', None)
            article.pop('calendarId', None)
            log(article, 'schedule', 'Đã bỏ lịch đăng bài dự kiến.', actor=username)
            return {'article': article, 'calendar': None}

        raw_date = body.get('plannedFor')
        try:
            planned_date = date.fromisoformat(raw_date)
            if planned_date.isoformat() != raw_date:
                raise ValueError()
        except (TypeError, ValueError):
            raise ApiError(422, 'Ngày đăng dự kiến phải có định dạng YYYY-MM-DD.') from None
        planned_time = (
            validate_planned_time(body['plannedTime'])
            if body.get('plannedTime')
            else default_planned_time(planned_date, effective_now)
        )

        if mode == 'existing':
            calendar_id = body.get('calendarId')
            if not isinstance(calendar_id, str) or not calendar_id.strip():
                raise ApiError(422, 'Hãy chọn một bộ lịch có sẵn.')
            plan = find_calendar(store.state, calendar_id)
            start_d = date.fromisoformat(plan['startDate'])
            offset = (planned_date - start_d).days
            if not 0 <= offset < 28:
                raise ApiError(422, 'Ngày chọn cần nằm trong khung 4 tuần của bộ lịch đã chọn.')
            existing_entry = next((entry for entry in plan['items'] if entry['articleId'] == article_id), None)
            if not (existing_entry and existing_entry.get('plannedFor') == raw_date):
                require_calendar_date(planned_date, today)
            if any(entry['articleId'] != article_id and entry['status'] != 'deleted' and entry['plannedFor'] == raw_date
                   for entry in plan['items']):
                raise ApiError(409, 'Ngày này trong bộ lịch đã có bài viết khác. Hãy chọn ngày trống.')
            week = offset // 7 + 1
            detach_from_other_plans(keep_plan_id=plan['id'])
            if existing_entry is not None:
                existing_entry['plannedFor'] = raw_date
                existing_entry['plannedTime'] = planned_time
                existing_entry['week'] = week
                existing_entry['autoPublishOnApprove'] = auto_publish
                existing_entry['status'] = _calendar_status_for_article(article, active_statuses)
            else:
                plan['items'].append(
                    _article_as_calendar_item(article, planned_date, planned_time, week, active_statuses, auto_publish)
                )
            plan['items'].sort(key=lambda entry: entry['plannedFor'])
            link_calendar_items(plan['items'])
            article['calendarId'] = plan['id']
            article['scheduledPublish'] = {
                'plannedFor': raw_date,
                'plannedTime': planned_time,
                'calendarId': plan['id'],
                'autoPublishOnApprove': auto_publish,
                'updatedAt': now(),
                'updatedBy': username,
            }
            log(article, 'schedule', f'Đã hẹn lịch đăng bài ngày {raw_date} lúc {planned_time}.', actor=username)
            return {'article': article, 'calendar': copy.deepcopy(plan)}

        # mode == 'new'
        require_calendar_date(planned_date, today)
        detach_from_other_plans(keep_plan_id=None)
        end_date = planned_date + timedelta(days=27)
        item = _article_as_calendar_item(article, planned_date, planned_time, 1, active_statuses, auto_publish)
        plan_status = (
            'running' if article.get('status') in active_statuses
            else 'completed_with_errors' if item['status'] == 'failed'
            else 'completed'
        )
        plan = {
            'id': uuid4().hex,
            'origin': 'manual',
            'promptSetKey': '',
            'promptSetOrigin': 'manual',
            'engine': article.get('engine', 'ai'),
            'createdBy': username,
            'startedBy': username,
            'startDate': raw_date,
            'endDate': end_date.isoformat(),
            'status': plan_status,
            'defaultPublishTime': DEFAULT_NEXT_DAY_TIME,
            'events': [{'at': now(), 'status': plan_status, 'articleId': article_id}],
            'items': [item],
        }
        plans.append(plan)
        article['calendarId'] = plan['id']
        article['scheduledPublish'] = {
            'plannedFor': raw_date,
            'plannedTime': planned_time,
            'calendarId': plan['id'],
            'autoPublishOnApprove': auto_publish,
            'updatedAt': now(),
            'updatedBy': username,
        }
        log(article, 'schedule', f'Đã tạo lịch đăng bài mới ngày {raw_date} lúc {planned_time}.', actor=username)
        return {'article': article, 'calendar': copy.deepcopy(plan)}


def checkpoint(state, article, active_statuses, compaction=None):
    if not article.get('calendarId'):
        return
    plan = find_calendar(state, article['calendarId'])
    item = next(i for i in plan['items'] if i['articleId'] == article['id'])
    status = ARTICLE_STATES.get(article['status'], article['status'])
    if article['status'] not in active_statuses and status != 'approved':
        status = 'review' if status == 'review' and article.get('content') and not article.get('lastError') else 'failed'
    point = {
        'stageIndex': article.get('stageIndex', -1), 'progress': article.get('progress', 0),
        'runCallCount': article.get('runCallCount', 0),
    }
    if article.get('lastError'):
        point['error'] = article['lastError']
    if compaction:
        item['compaction'] = compaction
    if (item['status'], item['checkpoint']) != (status, point):
        item.update(status=status, checkpoint=point)
        record(plan, status, item)
    finish_calendar(plan, state)


def mark_article_deleted(state, article):
    if not article.get('calendarId'):
        return
    plan = find_calendar(state, article['calendarId'])
    item = next(i for i in plan['items'] if i['articleId'] == article['id'])
    item.update(status='deleted', checkpoint={})
    for other in plan['items']:
        other['internalLinks'] = [link for link in other['internalLinks'] if link != article['id']]
    record(plan, 'deleted', item)
    finish_calendar(plan, state)


def sync_calendar_article_links(state, plan):
    # References are owned by the calendar and rendered inside the draft, not
    # part of model-authored prose or the public WordPress payload.
    authored = {a['id']: a for a in state['articles']
                if a.get('calendarId') == plan['id'] and a.get('content')}
    ready = {item['articleId']: authored[item['articleId']] for item in plan['items']
             if item['status'] in {'review', 'approved'} and item['articleId'] in authored}
    for item in plan['items']:
        article_id = item['articleId']
        if article_id not in authored:
            continue
        authored[article_id]['calendarRelatedArticles'] = [
            {'articleId': target, 'title': ready[target]['title']}
            for target in dict.fromkeys(item['internalLinks'])
            if article_id in ready and target != article_id and target in ready
        ][:2]


def finish_calendar(plan, state):
    if plan['status'] == 'running' and all(i['status'] in FINISHED for i in plan['items']):
        plan['status'] = 'completed_with_errors' if any(i['status'] == 'failed' for i in plan['items']) else 'completed'
        record(plan, plan['status'])
    if plan['status'] in {'completed', 'completed_with_errors'}:
        sync_calendar_article_links(state, plan)


def record_calendar_recovery(store, active_statuses):
    with store.lock:
        articles = {article['id']: article for article in store.state['articles']
                    if article['status'] in active_statuses}
        restored = []
        for plan in store.state.get('contentCalendars', []):
            if plan['status'] != 'running':
                continue
            for number, item in enumerate(plan['items'], 1):
                article = articles.get(item['articleId'])
                if article and article.get('calendarId') == plan['id'] and item['checkpoint']:
                    restored.append((article, number, len(plan['items'])))
        if not restored:
            return
        with store.atomic_change():
            for article, number, total in restored:
                stage = article.get('stageIndex', -1)
                if article.get('engine') == 'demo':
                    step = {-1: 'tìm nguồn', 0: 'viết bản thảo', 1: 'kiểm chứng bản thảo đã lưu',
                            2: 'hoàn tất kiểm tra'}.get(stage, 'xử lý bài')
                else:
                    step = {
                        -1: 'tìm nguồn và lập dàn ý',
                        0: 'viết từ dàn ý đã lưu' if article.get('outline') else 'viết bản thảo',
                        1: 'kiểm chứng bản thảo đã lưu',
                        2: 'rà soát bản thảo đã lưu',
                    }.get(stage, 'xử lý bài')
                log(article, 'calendar-recovery',
                    f'Máy chủ đã khởi động lại. Tiếp tục {step} cho bài {number}/{total} từ mốc đã lưu.',
                    'recovery')


def model_constraints(state, article, *, history_limit=HISTORY_CHAR_LIMIT):
    notes = [note['text'] for note in active_notes(state)]
    if not article.get('calendarId'):
        return ({'editorialDecisions': notes} if notes else None), None
    plan = find_calendar(state, article['calendarId'])
    item = next(i for i in plan['items'] if i['articleId'] == article['id'])
    by_id = {i['articleId']: i for i in plan['items']}
    summary = {
        'goal': {'article': item['title'], 'topic': item['topic']},
        'constraints': {'keyword': item['keyword'], 'editorialDecisions': notes,
                        'relatedTitles': [by_id[i]['title'] for i in item['internalLinks']]},
        'completedSteps': [{'title': i['title'], 'status': i['status']} for i in plan['items']
                           if i['status'] in FINISHED],
        'currentState': {'week': item['week'], 'plannedFor': item['plannedFor'], 'checkpoint': item['checkpoint']},
        'risksAndNextActions': 'Chỉ dùng dữ kiện có nguồn. Chuyển bài sang người duyệt sau khi xử lý.',
    }
    history = json.dumps(plan['events'], ensure_ascii=False)
    if len(history) <= history_limit:
        return {**summary, 'progressLog': plan['events']}, None
    if set(summary) != SUMMARY_FIELDS or not all(summary[k] for k in SUMMARY_FIELDS - {'completedSteps'}):
        raise ValueError('Bản rút gọn lịch nội dung thiếu mục bắt buộc.')
    return summary, {'fields': sorted(summary), 'historyChars': len(history), 'historyLimit': history_limit}
