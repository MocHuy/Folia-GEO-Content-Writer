"""Admin-triggered writing probe for UC-09 using an isolated newsroom fixture."""

import json
import logging
import re
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from ...agent.article_text import blocks, has_phrase
from ...agent.retrieval import snapshot
from ...agent.workflow import advance
from ...api.articles import ArticleAPI
from ...api.errors import ApiError
from backend.core.fixtures import TEMPLATE
from backend.tools.demos.n4_demo import sample
from ...paths import ROOT
from backend.contracts.llm_contracts import ProviderError
from ...shared.crypto_utils import now
from ...storage.workspace import Store
from .brand_memory import update_note
from .content_calendar import model_constraints
from .eval_calendar import check

FIXTURE = ROOT / 'evals/editorial/uc-09/model-memory.json'
REPORT = ROOT / '.local' / 'calendar-model-eval.json'
MAX_CALLS_PER_CASE = 3
PHASES = (
    ('retained', 'Viết sau khi lưu ghi nhớ A và B'),
    ('edited', 'Viết sau khi sửa ghi nhớ A'),
    ('deleted', 'Viết sau khi xóa ghi nhớ A'),
)


def draft_checks(article, data, phase):
    opening = data['opening' if phase == 'retained' else 'editedOpening']['phrase']
    closing = data['closing']['phrase']
    excerpt = re.sub(r'(?:\s+\[\d+\])+$', '', article['excerpt'].rstrip())
    text_blocks = [*blocks(article), ('metaDescription', article['metaDescription'])]
    violations = [path for path, value in text_blocks if has_phrase(value, data['forbiddenPhrase'])]
    checks = [
        check('Đoạn mở kết thúc theo ghi nhớ B', closing, excerpt[-len(closing):]),
        check(f'Vị trí chứa cụm bị cấm «{data["forbiddenPhrase"]}»', [], violations),
    ]
    if phase != 'deleted':
        checks.insert(0, check('Đoạn mở bắt đầu theo ghi nhớ A', opening, excerpt[:len(opening)]))
    if phase == 'edited':
        old_opening = data['opening']['phrase']
        stale = [path for path, value in text_blocks if has_phrase(value, old_opening)]
        checks.append(check('Vị trí còn giữ câu mở cũ sau khi sửa', [], stale))
    return checks


class CalendarModelEvaluation:
    def __init__(self, client, fixture=FIXTURE, report_path=REPORT):
        self.client = client
        self.fixture = fixture
        self.report_path = report_path
        self.lock = Lock()
        self.progress = None
        self.error = None

    def status(self):
        with self.lock:
            try:
                report = json.loads(self.report_path.read_text(encoding='utf-8'))
            except FileNotFoundError:
                report = None
            except (OSError, ValueError):
                raise ApiError(503, 'Chưa đọc được báo cáo model UC-09.') from None
            unavailable = ('Chưa cấu hình model.' if not self.client else
                           'Chưa có dữ liệu mẫu để chạy đánh giá UC-09.' if not self.fixture.is_file() else None)
            return {'unavailable': unavailable, 'report': report, 'progress': self.progress, 'error': self.error}

    def reserve(self):
        with self.lock:
            if self.progress is not None:
                raise ApiError(409, 'UC-09 đang có một lượt đánh giá.')
            if not self.client:
                raise ApiError(503, 'Chưa cấu hình model.')
            try:
                data = json.loads(self.fixture.read_text(encoding='utf-8'))
                if data['useCase'] != 'UC-09' or not all(isinstance(value, str) and value.strip() for value in (
                        data['opening']['note'], data['opening']['phrase'],
                        data['editedOpening']['note'], data['editedOpening']['phrase'],
                        data['closing']['note'], data['closing']['phrase'], data['forbiddenPhrase'], data['sourceText'])):
                    raise ValueError('Invalid UC-09 model fixture')
                self.report_path.parent.mkdir(parents=True, exist_ok=True)
            except (OSError, ValueError, KeyError, TypeError):
                raise ApiError(503, 'Chưa mở được bộ mẫu hoặc thư mục báo cáo UC-09.') from None
            self.progress = {'completed': 0, 'total': len(PHASES)}
            self.error = None
            return data

    def run(self, data):
        report = {'model': self.client.model, 'providerCalls': 0, 'total': len(PHASES), 'cases': [], 'error': None}

        try:
            seed = sample()
            outline = seed['outline']
            sources = [*seed['sources'], snapshot({
                'id': 'uc09-tea-trial', 'title': 'Ghi chú buổi thử nội bộ của Hiên Trà',
                'content': data['sourceText'], 'domain': 'local',
                'origin': 'self-authored-fixture', 'originalUrl': None,
            })]
            ai = {'model': self.client.model, 'models': [self.client.model]}
            with TemporaryDirectory() as directory:
                initial = {**TEMPLATE, 'articles': [], 'sources': []}
                store = Store(f'{directory}/memory.sqlite3', initial_state=initial)
                opening = update_note(store, None, data['opening']['note'])
                update_note(store, None, data['closing']['note'])
                for phase, title in PHASES:
                    if phase == 'edited':
                        update_note(store, opening['id'], data['editedOpening']['note'])
                    elif phase == 'deleted':
                        update_note(store, opening['id'], delete=True)
                    store = Store(store.path)
                    article = ArticleAPI(store, self.client).prepare({
                        'title': outline['title'], 'keyword': outline['primary_keyword'],
                        'targetPrompts': outline['target_prompts'], 'researchMode': 'library',
                    }, ai)
                    article.update(status='writing', stageIndex=0, outline=deepcopy(outline),
                                   brandSnapshot=deepcopy(seed['brand']), evidenceSources=deepcopy(sources),
                                   sourceIds=[source['id'] for source in sources], maxRunCalls=MAX_CALLS_PER_CASE)
                    context, _ = model_constraints(store.state, article)
                    try:
                        advance(article, store.state, self.client, editorial_context=context)
                    finally:
                        report['providerCalls'] += article['runCallCount']
                    with store.atomic_change():
                        store.state['articles'].append(article)
                    notes = (context or {}).get('editorialDecisions', [])
                    expected_notes = [data['closing']['note']]
                    if phase != 'deleted':
                        key = 'opening' if phase == 'retained' else 'editedOpening'
                        expected_notes.insert(0, data[key]['note'])
                    checks = [check('Ghi nhớ được nạp lại', expected_notes, notes), *draft_checks(article, data, phase)]
                    report['cases'].append({
                        'id': phase, 'title': title, 'notes': notes,
                        'paragraph': article['excerpt'], 'checks': checks,
                        'passed': all(check['passed'] for check in checks),
                    })
                    with self.lock:
                        self.progress = {'completed': len(report['cases']), 'total': report['total']}
        except ProviderError as error:
            _, title = PHASES[len(report['cases'])]
            report['error'] = f'{title}: {error} ({error.code})'
            if error.schema_issues:
                fields = ', '.join(f'{issue["path"]} ({issue["keyword"]})' for issue in error.schema_issues[:3])
                report['error'] += f' Trường cần kiểm tra: {fields}.'
        except Exception:
            logging.getLogger(__name__).exception('UC-09 model evaluation failed')
            report['error'] = 'Lượt đánh giá UC-09 dừng do lỗi xử lý.'
        finally:
            report['finishedAt'] = now()
            with self.lock:
                try:
                    with TemporaryDirectory(dir=self.report_path.parent) as directory:
                        pending = Path(directory) / self.report_path.name
                        pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                        pending.replace(self.report_path)
                except OSError:
                    logging.getLogger(__name__).exception('Could not save UC-09 report')
                    self.error = 'Chưa lưu được báo cáo model UC-09.'
                finally:
                    self.progress = None
