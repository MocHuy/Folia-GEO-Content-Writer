"""UC-09 offline workflow checks using temporary stores and the demo worker."""

import copy
import json
from pathlib import Path
from subprocess import SubprocessError
from tempfile import TemporaryDirectory
from textwrap import shorten

from ...api.articles import ArticleAPI
from ...api.prompt_dedup import PromptDedupAPI
from backend.core.fixtures import TEMPLATE
from ...paths import ROOT
from backend.domains.brand.prompt_generation import normalized
from backend.core.runtime import ACTIVE, tick
from ...storage.workspace import Store
from .brand_memory import update_note
from .content_calendar import (
    HISTORY_CHAR_LIMIT, SUMMARY_FIELDS, find_calendar, model_constraints, queue_next, save_calendar, start_calendar,
)
from .eval_calendar_restart import launch, prepare_restart_case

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


def article_for_recovery_check(article):
    # Navigation is attached once all its targets exist; prose, prior review
    # data, IDs and trace must still be byte-for-byte equivalent.
    return {key: value for key, value in article.items() if key != 'calendarRelatedArticles'}


def calendar_results(store, calendar_id, restarts):
    checks = []
    for _ in range(10):
        run_tick(store)
    completed = copy.deepcopy({a['id']: article_for_recovery_check(a) for a in store.state['articles']
                               if a['status'] == 'review'})
    if restarts:
        third = find_calendar(store.state, calendar_id)['items'][2]
        checks.append(check('Bài số 3 khi dừng', 'drafting, checkpoint 1',
                            f"{third['status']}, checkpoint {(third['checkpoint'] or {}).get('stageIndex', 'Chưa có')}"))
    for index in range(restarts):
        before = copy.deepcopy(find_calendar(store.state, calendar_id))
        store = Store(store.path)
        restored = find_calendar(store.state, calendar_id)
        checks.append(check(f'Mở lại lần {index + 1}: dữ liệu lịch và ID bài',
                            'Giữ nguyên', 'Giữ nguyên' if restored == before else 'Đã thay đổi'))
        restored_step = (restored['items'][2]['checkpoint'] or {}).get('stageIndex', 'Chưa có')
        run_tick(store)
        advanced = find_calendar(store.state, calendar_id)['items'][2]
        advanced_step = (advanced['checkpoint'] or {}).get('stageIndex', 'Chưa có')
        same_id = advanced['articleId'] == before['items'][2]['articleId']
        checks.append(check(f'Mở lại lần {index + 1}: bước tiếp theo của bài số 3',
                            f'Cùng ID, {index + 1} → {index + 2}',
                            f'{"Cùng ID" if same_id else "Đổi ID"}, {restored_step} → {advanced_step}'))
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
        preserved = sum(completed.get(a['id']) == article_for_recovery_check(a) for a in store.state['articles'])
        checks.append(check('Hai bài đã xong trước khi dừng', '2/2 giữ nguyên', f'{preserved}/2 giữ nguyên'))
        for item in items:
            steps = [event['stageIndex'] for event in result['events']
                     if event.get('articleId') == item['articleId']]
            checks.append(check(f"Checkpoint: {item['title']}", '-1 → 0 → 1 → 2 → 3',
                                ' → '.join(map(str, steps)) or 'Chưa có bước'))
    else:
        weeks = [sum(i['week'] == week for i in items) for week in range(1, 5)]
        checks.append(check('Số bài từ tuần 1 đến tuần 4', '2, 2, 2, 2', ', '.join(map(str, weeks))))
        checks.append(check('Số từ khóa chính riêng biệt', 8, len({normalized(i['keyword']) for i in items})))
        titles = {i['articleId']: i['title'] for i in items}
        authored = {a['id']: a for a in store.state['articles']}
        for item in items:
            targets = item['internalLinks']
            valid = len(targets) == len(set(targets)) == 2 and set(targets) <= (
                set(titles) & set(article_ids)) - {item['articleId']}
            checks.append(check(f"Đích liên kết: {item['title']}", '2 bài khác trong lịch',
                                [titles.get(target, f'ID không có trong lịch: {target}') for target in targets],
                                passed=valid))
            saved_links = authored.get(item['articleId'], {}).get('calendarRelatedArticles', [])
            saved_destinations = [link['articleId'] for link in saved_links]
            checks.append(check(f"Liên kết trong bản thảo: {item['title']}", '2 liên kết đến bài đã lưu',
                                [link['title'] for link in saved_links],
                                passed=valid and saved_destinations == targets and
                                all(link['title'] == authored[link['articleId']]['title'] for link in saved_links)))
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


def memory_results(store, data, *, change):
    note = update_note(store, None, data['memoryNote'])
    expected_notes = [note['text']]
    if change:
        extra = update_note(store, None, data['keepMemoryNote'])
        expected_notes.append(extra['text'])
    store = Store(store.path)
    run_tick(store)
    first = store.state['articles'][0]
    context, _ = model_constraints(store.state, first)
    checks = [check('Ghi nhớ nhận được ở phiên mới', expected_notes,
                    context['constraints'].get('editorialDecisions'))]
    if change:
        if change == 'edit':
            updated = update_note(store, note['id'], data['editedMemoryNote'])
            checks.append(check('ID ghi nhớ sau khi sửa', note['id'], updated['id']))
            expected_notes[0] = data['editedMemoryNote']
            label = 'Ghi nhớ nhận được sau khi sửa A và mở lại'
        else:
            update_note(store, note['id'], delete=True)
            expected_notes.pop(0)
            label = 'Ghi nhớ nhận được sau khi xóa A và mở lại'
        store = Store(store.path)
        for _ in range(4):
            run_tick(store)
        second = store.state['articles'][0]
        context, _ = model_constraints(store.state, second)
        checks.extend([
            check('Bài nhận ghi nhớ sau khi cập nhật', 'Bài kế tiếp',
                  'Bài kế tiếp' if first['id'] != second['id'] else 'Vẫn là bài ban đầu'),
            check(label, expected_notes, context['constraints'].get('editorialDecisions')),
        ])
    return checks


def process_restart_results(directory, data, prompt_input):
    try:
        prepare_restart_case(directory, data, prompt_input)
        stopped = launch(directory, 'before')
        continued = launch(directory, 'after')
    except (OSError, RuntimeError, ValueError, SubprocessError) as error:
        return [check('Thực thi ca tắt và mở lại backend', 'Hoàn tất', str(error))], []

    before, reopened, final = stopped['snapshot'], continued['snapshot'], continued['final']
    old_trace = before['trace']
    recovery = reopened['trace'][len(old_trace):]
    new_events = final['trace'][len(reopened['trace']):]
    recovered = len(recovery) == 1 and recovery[0]['node'] == 'calendar-recovery'
    preserved = reopened['trace'][:len(old_trace)] == old_trace and final['trace'][:len(reopened['trace'])] == reopened['trace']
    checks = [
        check('Dừng tiến trình cũ, dùng tiến trình mới', True,
              stopped['exitCode'] != 0 and continued['exitCode'] == 0 and stopped['pid'] != continued['pid']),
        check('Hai bài đã vào chờ duyệt khi tắt', 2, before['reviewCount']),
        check('Đã có đoạn mở trong worker trước khi tắt', True, bool(stopped['pendingExcerpt'])),
        check('Bài thứ ba giữ nguyên ID', before['articleId'], reopened['articleId']),
        check('Checkpoint bài thứ ba được nạp lại', before['checkpoint'], reopened['checkpoint']),
        check('Lịch sử cũ giữ nguyên sau khi chạy tiếp', True, preserved),
        check('Lịch sử có mốc máy chủ khởi động lại', True, recovered),
        check('Đoạn mở được lưu khi mở lại', 'Chưa có', reopened['excerpt'] or 'Chưa có',
              passed=not reopened['excerpt']),
        check('Chạy lại đúng bước viết, giữ bước tìm nguồn đã xong', ['writer', 'fact-check', 'approval'],
              [event['node'] for event in new_events]),
        check('Bản thảo cuối của bài thứ ba có đoạn mở', True, bool(final['excerpt'])),
        check('Hai bài đầu giữ nguyên', True, before['firstTwo'] == final['firstTwo']),
        check('Trạng thái lịch', 'completed', final['calendarStatus']),
        check('Số bài chờ duyệt', 8, final['reviewCount']),
        check('Tám bài giữ đúng ID của lịch, không trùng', True,
              len(final['articleIds']) == 8 and set(final['articleIds']) == set(final['plannedIds'])),
    ]
    steps = {'start': 'Bắt đầu bài', 'research': 'Tìm nguồn', 'writer': 'Viết bản thảo',
             'fact-check': 'Kiểm chứng', 'approval': 'Chờ duyệt'}
    comparison = [
        {'label': 'Tiến trình', 'before': str(stopped['pid']), 'after': str(continued['pid'])},
        {'label': 'ID bài thứ ba', 'before': before['articleId'], 'after': reopened['articleId']},
        {'label': 'Checkpoint khi nạp dữ liệu', 'before': str(before['checkpoint']), 'after': str(reopened['checkpoint'])},
        {'label': 'Lịch sử tại mốc ngắt và mở lại',
         'before': '\n'.join(steps.get(event['node'], event['message']) for event in old_trace),
         'after': '\n'.join(steps.get(event['node'], event['message']) for event in reopened['trace'])},
        {'label': 'Đoạn mở',
         'before': f"Trong worker, chưa lưu: {shorten(stopped['pendingExcerpt'], 280, placeholder='…')}",
         'after': '\n'.join(f"{label}: {shorten(excerpt, 280, placeholder='…') or 'Chưa có'}"
                            for label, excerpt in [('Vừa mở lại', reopened['excerpt']),
                                                   ('Bản thảo cuối', final['excerpt'])])},
    ]
    return checks, comparison


def evaluate_calendar():
    data = json.loads((FIXTURE_DIR / 'cases.json').read_text(encoding='utf-8'))
    prompt_input = json.loads((FIXTURE_DIR / 'prompt-set.json').read_text(encoding='utf-8'))
    restart_counts = {'calendar-completes': 0, 'calendar-restarts': 1, 'calendar-restarts-twice': 2}
    memory_changes = {'calendar-remembers': None, 'calendar-edits-memory': 'edit', 'calendar-forgets': 'delete'}
    cases = []
    for case in data['cases']:
        case_id = case['id']
        evidence = []
        with TemporaryDirectory() as directory:
            if case_id == 'calendar-process-restart':
                checks, evidence = process_restart_results(Path(directory), data, prompt_input)
            else:
                store, calendar_id = fixture_store(directory, data['startDate'], prompt_input)
                if case_id in restart_counts:
                    checks = calendar_results(store, calendar_id, restart_counts[case_id])
                elif case_id == 'calendar-compacts':
                    note = update_note(store, None, data['memoryNote'])
                    checks = compaction_results(store, calendar_id, note['text'])
                elif case_id in memory_changes:
                    checks = memory_results(store, data, change=memory_changes[case_id])
                else:
                    raise ValueError(f'Chưa có kiểm tra cho ca {case_id}.')
        result = {**case, 'checks': checks, 'passed': all(item['passed'] for item in checks)}
        if evidence:
            result['comparison'] = evidence
        cases.append(result)
    return {'mode': 'offline-workflow-fixture', 'providerCalls': 0, 'cases': cases,
            'passed': sum(case['passed'] for case in cases), 'total': len(cases)}
