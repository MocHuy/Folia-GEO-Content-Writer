"""UC-09 offline workflow checks using temporary stores and the demo worker."""

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ...api.articles import ArticleAPI
from ...api.prompt_dedup import PromptDedupAPI
from ...demo import TEMPLATE
from ...paths import ROOT
from ...prompt_generation import normalized
from ...runtime import ACTIVE, tick
from ...storage.workspace import Store
from .brand_memory import update_note
from .content_calendar import (
    HISTORY_CHAR_LIMIT, SUMMARY_FIELDS, find_calendar, model_constraints, queue_next, save_calendar, start_calendar,
)

FIXTURE_DIR = ROOT / 'evals' / 'editorial' / 'uc-09'


def fixture_store(directory, start_date, prompt_input):
    path = Path(directory) / 'calendar.sqlite3'
    initial = {**TEMPLATE, 'articles': [], 'sources': []}
    store = Store(path, initial_state=initial)
    source = PromptDedupAPI(store).import_input(prompt_input)
    calendar = save_calendar(store, {'promptSetKey': source['key'], 'startDate': start_date,
                                     'engine': 'demo'}, 'offline-writer')
    start_calendar(store, calendar['id'], 'offline-writer', None)
    return store, calendar['id']


def run_tick(store):
    queue_next(store, ArticleAPI(store, None), None, ACTIVE)
    tick(store, None)


def check(label, expected, actual, *, passed=None):
    def display(value):
        if isinstance(value, list):
            return '\n'.join(map(str, value)) or 'Không có'
        return 'Chưa ghi nhận' if value is None else str(value)

    return {'label': label, 'expected': display(expected), 'actual': display(actual),
            'passed': expected == actual if passed is None else passed}


def calendar_results(store, calendar_id, restarts):
    checks = []
    for _ in range(10):
        run_tick(store)
    completed = copy.deepcopy({a['id']: a for a in store.state['articles']
                               if a['status'] == 'review'})
    if restarts:
        third = find_calendar(store.state, calendar_id)['items'][2]
        checks.append(check('Bài số 3 khi dừng', 'drafting · checkpoint 1',
                            f"{third['status']} · checkpoint {(third['checkpoint'] or {}).get('stageIndex', '—')}"))
    for index in range(restarts):
        before = copy.deepcopy(find_calendar(store.state, calendar_id))
        store = Store(store.path)
        restored = find_calendar(store.state, calendar_id)
        checks.append(check(f'Mở lại lần {index + 1} · dữ liệu lịch và ID bài',
                            'Giữ nguyên', 'Giữ nguyên' if restored == before else 'Đã thay đổi'))
        restored_step = (restored['items'][2]['checkpoint'] or {}).get('stageIndex', '—')
        run_tick(store)
        advanced = find_calendar(store.state, calendar_id)['items'][2]
        advanced_step = (advanced['checkpoint'] or {}).get('stageIndex', '—')
        same_id = advanced['articleId'] == before['items'][2]['articleId']
        checks.append(check(f'Mở lại lần {index + 1} · bước tiếp theo của bài số 3',
                            f'Cùng ID · {index + 1} → {index + 2}',
                            f'{"Cùng ID" if same_id else "Đổi ID"} · {restored_step} → {advanced_step}'))
    for _ in range(32):
        run_tick(store)
    result = find_calendar(store.state, calendar_id)
    items = result['items']
    article_ids = [article['id'] for article in store.state['articles']]
    checks.extend([
        check('Trạng thái lịch', 'completed', result['status']),
        check('Số bài đã lưu', 8, len(article_ids)),
        check('Số ID bài riêng biệt', 8, len(set(article_ids))),
        check('Số bài đã lưu đúng ID kế hoạch', 8, len(set(article_ids) & {i['articleId'] for i in items})),
        check('Số bài chờ duyệt', 8, sum(i['status'] == 'review' for i in items)),
    ])
    if restarts:
        preserved = sum(completed.get(a['id']) == a for a in store.state['articles'])
        checks.append(check('Hai bài đã xong trước khi dừng', '2/2 giữ nguyên', f'{preserved}/2 giữ nguyên'))
        for item in items:
            steps = [event['stageIndex'] for event in result['events']
                     if event.get('articleId') == item['articleId']]
            checks.append(check(f"Checkpoint · {item['title']}", '-1 → 0 → 1 → 2 → 3',
                                ' → '.join(map(str, steps)) or 'Chưa có bước'))
    else:
        weeks = [sum(i['week'] == week for i in items) for week in range(1, 5)]
        checks.append(check('Số bài từ tuần 1 đến tuần 4', '2 – 2 – 2 – 2', ' – '.join(map(str, weeks))))
        checks.append(check('Số từ khóa chính riêng biệt', 8, len({normalized(i['keyword']) for i in items})))
        titles = {i['articleId']: i['title'] for i in items}
        for item in items:
            targets = item['internalLinks']
            valid = len(targets) == len(set(targets)) == 2 and set(targets) <= (
                set(titles) & set(article_ids)) - {item['articleId']}
            checks.append(check(f"Đích liên kết · {item['title']}", '2 bài khác trong lịch',
                                [titles.get(target, f'ID không có trong lịch: {target}') for target in targets],
                                passed=valid))
    return checks


def compaction_results(store, calendar_id, note):
    for _ in range(24):
        run_tick(store)
    article = store.state['articles'][0]
    raw, _ = model_constraints(store.state, article, history_limit=100_000)
    compact, measure = model_constraints(store.state, article)
    history_chars = len(json.dumps(raw.get('progressLog', []), ensure_ascii=False))
    checks = [
        check('Lịch sử tiến độ trước rút gọn', f'> {HISTORY_CHAR_LIMIT} ký tự',
              f'{history_chars} ký tự', passed=bool(measure) and history_chars > HISTORY_CHAR_LIMIT),
        check('Năm mục của bản rút gọn', sorted(SUMMARY_FIELDS), sorted(compact)),
    ]
    constraints = compact.get('constraints', {})
    for key, label in (('keyword', 'Từ khóa chính'), ('relatedTitles', 'Hai bài liên quan')):
        checks.append(check(label, raw.get('constraints', {}).get(key), constraints.get(key)))
    checks.append(check('Ghi nhớ còn hiệu lực', [note], constraints.get('editorialDecisions')))
    plan = find_calendar(store.state, calendar_id)
    event = {'status': 'drafting', 'detail': ''}
    overhead = len(json.dumps([event], ensure_ascii=False))
    for limit, expected in ((HISTORY_CHAR_LIMIT, 'Giữ lịch sử'), (HISTORY_CHAR_LIMIT + 1, 'Rút gọn')):
        sample = {**plan, 'events': [{**event, 'detail': 'x' * (limit - overhead)}]}
        state = {**store.state, 'contentCalendars': [sample]}
        context, meta = model_constraints(state, article)
        mode = 'Rút gọn' if meta and 'progressLog' not in context else 'Giữ lịch sử' if 'progressLog' in context else 'Thiếu lịch sử'
        checks.append(check(f'Lịch sử đúng {limit} ký tự', expected, mode))
    return checks


def memory_results(store, data, *, delete):
    note = update_note(store, None, data['memoryNote'])
    expected_notes = [note['text']]
    if delete:
        extra = update_note(store, None, data['keepMemoryNote'])
        expected_notes.append(extra['text'])
    store = Store(store.path)
    run_tick(store)
    first = store.state['articles'][0]
    context, _ = model_constraints(store.state, first)
    checks = [check('Ghi nhớ nhận được ở phiên mới', expected_notes,
                    context['constraints'].get('editorialDecisions'))]
    if delete:
        update_note(store, note['id'], delete=True)
        store = Store(store.path)
        for _ in range(4):
            run_tick(store)
        second = store.state['articles'][0]
        context, _ = model_constraints(store.state, second)
        checks.extend([
            check('Bài nhận ghi nhớ sau khi xóa', 'Bài kế tiếp',
                  'Bài kế tiếp' if first['id'] != second['id'] else 'Vẫn là bài ban đầu'),
            check('Ghi nhớ nhận được sau khi xóa A và mở lại', [extra['text']],
                  context['constraints'].get('editorialDecisions')),
        ])
    return checks


def evaluate_calendar():
    data = json.loads((FIXTURE_DIR / 'cases.json').read_text(encoding='utf-8'))
    prompt_input = json.loads((FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    restart_counts = {'calendar-completes': 0, 'calendar-restarts': 1, 'calendar-restarts-twice': 2}
    cases = []
    for case in data['cases']:
        case_id = case['id']
        with TemporaryDirectory() as directory:
            store, calendar_id = fixture_store(directory, data['startDate'], prompt_input)
            if case_id in restart_counts:
                checks = calendar_results(store, calendar_id, restart_counts[case_id])
            elif case_id == 'calendar-compacts':
                note = update_note(store, None, data['memoryNote'])
                checks = compaction_results(store, calendar_id, note['text'])
            elif case_id in {'calendar-remembers', 'calendar-forgets'}:
                checks = memory_results(store, data, delete=case_id == 'calendar-forgets')
            else:
                raise ValueError(f'Chưa có kiểm tra cho ca {case_id}.')
        cases.append({**case, 'checks': checks, 'passed': all(item['passed'] for item in checks)})
    return {'mode': 'offline-workflow-fixture', 'providerCalls': 0, 'cases': cases,
            'passed': sum(case['passed'] for case in cases), 'total': len(cases)}
