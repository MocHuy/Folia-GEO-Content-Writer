"""Restart an isolated Folia process while a fixture draft is still in memory."""

import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Event
from time import monotonic, sleep

from ...api.prompt_dedup import PromptDedupAPI
from ...paths import ROOT
from ...shared.crypto_utils import digest
from .content_calendar import find_calendar, save_calendar, start_calendar


WAIT_SECONDS = 20


def prepare_restart_case(directory, data, prompt_input):
    from ...app import create_app

    app = create_app(directory / 'workspace.sqlite3')
    username = 'uc09_eval'
    app.state.auth.register(username, 'Offline-eval-password!')
    room = app.state.newsrooms.create(username, 'Hiên Trà', {
        'name': 'Hiên Trà', 'description': 'Tòa soạn mẫu để thử khôi phục lịch.',
        'audience': 'Người mới pha trà', 'voice': 'Rõ ràng, gần gũi',
    })
    store = app.state.newsroom_services.get(room['id'], room['name']).store
    prompt = PromptDedupAPI(store).import_input(prompt_input)
    plan = save_calendar(store, {'promptSetKey': prompt['key'], 'startDate': data['startDate'],
                                 'engine': 'demo'}, username)
    start_calendar(store, plan['id'], username, None)
    (directory / 'run.json').write_text(json.dumps({
        'calendarId': plan['id'], 'articleId': plan['items'][2]['articleId'],
    }), encoding='utf-8')


def take_snapshot(store, calendar_id):
    with store.lock:
        plan = find_calendar(store.state, calendar_id)
        items = plan['items']
        articles = {article['id']: article for article in store.state['articles']}
        third = articles[items[2]['articleId']]
        return {
            'calendarStatus': plan['status'],
            'checkpoint': items[2]['checkpoint']['stageIndex'],
            'articleId': third['id'],
            'excerpt': third['excerpt'],
            'trace': [{'id': event['id'], 'node': event['node'], 'message': event['message']}
                      for event in third['trace']],
            'firstTwo': [digest({key: value for key, value in articles[item['articleId']].items()
                                 if key != 'calendarRelatedArticles'}, sort_keys=True) for item in items[:2]],
            'reviewCount': sum(item['status'] == 'review' for item in items),
            'articleIds': [article['id'] for article in store.state['articles']],
            'plannedIds': [item['articleId'] for item in items],
        }


def run_child(directory, phase):
    from fastapi.testclient import TestClient
    from backend.core import runtime
    from ...app import create_app

    run = json.loads((directory / 'run.json').read_text(encoding='utf-8'))
    app = create_app(directory / 'workspace.sqlite3', tick_seconds=0.02)
    demo_step = runtime.demo_step
    reached_writer = Event()
    result = {'pid': os.getpid()}

    def publish():
        path = directory / f'{phase}.json'
        pending = path.with_suffix('.tmp')
        pending.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
        pending.replace(path)

    def observe_writer(candidate, state):
        if candidate['id'] != run['articleId'] or candidate['stageIndex'] != 0:
            return demo_step(candidate, state)
        # Capture the real saved state before the worker commits the new draft.
        store = app.state.newsroom_services.active()[0].store
        result['snapshot'] = take_snapshot(store, run['calendarId'])
        demo_step(candidate, state)
        if phase == 'before':
            result['pendingExcerpt'] = candidate['excerpt']
            publish()
            Event().wait()
        reached_writer.set()

    runtime.demo_step = observe_writer
    with TestClient(app):
        if not reached_writer.wait(WAIT_SECONDS):
            raise TimeoutError('Bài thứ ba chưa đến bước viết trong thời gian chờ.')
        store = app.state.newsroom_services.active()[0].store
        deadline = monotonic() + WAIT_SECONDS
        while monotonic() < deadline:
            final = take_snapshot(store, run['calendarId'])
            if final['calendarStatus'] != 'running':
                result['final'] = final
                publish()
                return
            sleep(0.05)
        raise TimeoutError('Lịch chưa hoàn tất trong thời gian chờ.')


def launch(directory, phase):
    path = directory / f'{phase}.json'
    with (directory / f'{phase}.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen(
            [sys.executable, '-m', __spec__.name, str(directory), phase],
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
        )
        try:
            deadline = monotonic() + 2 * WAIT_SECONDS
            while not path.exists():
                if process.poll() is not None:
                    raise RuntimeError(f'Tiến trình {phase} thoát trước khi ghi kết quả.')
                if monotonic() >= deadline:
                    raise TimeoutError(f'Tiến trình {phase} chưa tới mốc cần kiểm.')
                sleep(0.05)
            result = json.loads(path.read_text(encoding='utf-8'))
            if phase == 'before':
                if process.poll() is not None:
                    raise RuntimeError('Tiến trình đã tự thoát trước khi bị tắt.')
                process.kill()
            result['exitCode'] = process.wait(timeout=5)
            return result
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)


if __name__ == '__main__':
    run_child(Path(sys.argv[1]), sys.argv[2])
