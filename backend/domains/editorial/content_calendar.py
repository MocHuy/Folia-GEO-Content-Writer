"""Plan and checkpoint newsroom work without taking over article approval."""

import copy
import json
from datetime import date, timedelta
from itertools import zip_longest
from uuid import uuid4

from ...agent.events import log
from ...api.errors import ApiError, text
from ...prompt_generation import normalized
from ...shared.crypto_utils import now
from .brand_memory import active_notes

ARTICLE_COUNT = 8
HISTORY_CHAR_LIMIT = 4000
FINISHED = {'review', 'approved', 'failed', 'deleted'}
ARTICLE_STATES = {'writing': 'drafting', 'checking': 'drafting', 'published': 'approved'}
SUMMARY_FIELDS = {'goal', 'constraints', 'completedSteps', 'currentState', 'risksAndNextActions'}


def plan_calendar(prompt_set, start_date):
    groups = {}
    for prompt in prompt_set['prompts']:
        groups.setdefault(prompt['topic'], []).append(prompt)
    items, keywords, titles = [], set(), set()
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
            week, position = divmod(len(items), 2)
            items.append({
                'articleId': str(uuid4()), 'title': title, 'topic': prompt['topic'],
                'keyword': keyword, 'intent': prompt['intent'],
                'targetPrompt': {'id': prompt['id'], 'text': title},
                'week': week + 1, 'plannedFor': (start_date + timedelta(days=7 * week + 3 * position)).isoformat(),
                'status': 'todo', 'checkpoint': None,
            })
            if len(items) == ARTICLE_COUNT:
                break
        if len(items) == ARTICLE_COUNT:
            break
    if len(items) != ARTICLE_COUNT:
        raise ApiError(422, 'Bộ prompt cần đủ 8 chủ đề bài viết với từ khóa chính khác nhau.')
    for item in items:
        neighbors = sorted((other for other in items if other is not item),
                           key=lambda other: other['topic'] != item['topic'])
        item['internalLinks'] = [other['articleId'] for other in neighbors[:2]]
    return items


def save_calendar(store, body, username):
    key = text(body.get('promptSetKey'), 'Bộ prompt UC-01', 1, 80)
    try:
        raw_date = body.get('startDate')
        start_date = date.fromisoformat(raw_date)
        if start_date.isoformat() != raw_date:
            raise ValueError()
        end_date = start_date + timedelta(days=27)
    except (ValueError, TypeError, OverflowError):
        raise ApiError(400, 'Ngày bắt đầu phải có định dạng YYYY-MM-DD.') from None
    engine = body.get('engine', 'ai')
    if engine not in ('ai', 'demo'):
        raise ApiError(400, 'Chế độ tạo bài không hợp lệ.')
    with store.atomic_change() as db:
        raw = db.execute('SELECT data FROM b04_inputs WHERE key=?', (key,)).fetchone()
        if raw is None:
            raise ApiError(404, 'Chưa có bộ prompt UC-01 này trong tòa soạn.')
        source = json.loads(raw[0])
        plans = store.state.setdefault('contentCalendars', [])
        plan = next((p for p in plans if (p['promptSetKey'], p['startDate'], p['engine'])
                     == (key, start_date.isoformat(), engine)), None)
        if plan is None:
            plan = {
                'id': uuid4().hex, 'promptSetKey': key, 'promptSetOrigin': source['origin'],
                'engine': engine, 'createdBy': username, 'startDate': start_date.isoformat(),
                'endDate': end_date.isoformat(), 'status': 'planned', 'events': [],
                'items': plan_calendar(source['prompt_set'], start_date),
            }
            record(plan, 'planned')
            plans.append(plan)
        return copy.deepcopy(plan)


def find_calendar(state, calendar_id):
    calendar = next((p for p in state.get('contentCalendars', []) if p['id'] == calendar_id), None)
    if calendar is None:
        raise ApiError(404, 'Không tìm thấy lịch nội dung.')
    return calendar


def record(plan, status, item=None):
    event = {'at': now(), 'status': status}
    if item is not None:
        event.update(articleId=item['articleId'], **item['checkpoint'])
    plan['events'].append(event)


def start_calendar(store, calendar_id, username, ai_client):
    with store.atomic_change():
        plan = find_calendar(store.state, calendar_id)
        if plan['status'] == 'planned':
            if plan['engine'] == 'ai' and not ai_client:
                raise ApiError(503, 'Chưa cấu hình AI để chạy lịch.')
            if any(p['status'] == 'running' for p in store.state['contentCalendars']):
                raise ApiError(409, 'Tòa soạn đang chạy một lịch nội dung.')
            plan.update(status='running', startedBy=username)
            record(plan, 'running')
        return copy.deepcopy(plan)


def queue_next(store, articles, ai_client, active_statuses):
    with store.lock:
        plan = next((p for p in store.state.get('contentCalendars', []) if p['status'] == 'running'), None)
        if plan is None or any(i['status'] not in FINISHED | {'todo'} for i in plan['items']):
            return
        if sum(a['status'] in active_statuses for a in store.state['articles']) >= 5:
            return
        item = next((i for i in plan['items'] if i['status'] == 'todo'), None)
        if item is None:
            return
        model = getattr(ai_client, 'model', None)
        if plan['engine'] == 'ai' and not model:
            return
        with store.atomic_change():
            article = articles.prepare({
                'title': item['title'], 'keyword': item['keyword'], 'intent': item['intent'],
                'targetPrompts': [item['targetPrompt']], 'engine': plan['engine'], 'researchMode': 'library',
            }, {'model': model, 'models': getattr(ai_client, 'models', [model])},
                {'username': plan['startedBy']}, article_id=item['articleId'])
            article['calendarId'] = plan['id']
            store.state['articles'].insert(0, article)
            checkpoint(store.state, article, active_statuses)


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
    finish_calendar(plan)


def mark_article_deleted(state, article):
    if not article.get('calendarId'):
        return
    plan = find_calendar(state, article['calendarId'])
    item = next(i for i in plan['items'] if i['articleId'] == article['id'])
    item.update(status='deleted', checkpoint={})
    for other in plan['items']:
        other['internalLinks'] = [link for link in other['internalLinks'] if link != article['id']]
    record(plan, 'deleted', item)
    finish_calendar(plan)


def finish_calendar(plan):
    if plan['status'] == 'running' and all(i['status'] in FINISHED for i in plan['items']):
        plan['status'] = 'completed_with_errors' if any(i['status'] == 'failed' for i in plan['items']) else 'completed'
        record(plan, plan['status'])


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
