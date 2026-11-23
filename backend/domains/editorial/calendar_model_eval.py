"""Admin-triggered writing probe for UC-09 using an isolated newsroom fixture."""

import json
import logging
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from ...agent.workflow import advance
from ...api.articles import ArticleAPI
from ...api.errors import ApiError
from ...demo import TEMPLATE
from ...n4_demo import sample
from ...paths import ROOT
from ...prompt_generation import normalized
from ...provider import ProviderError
from ...shared.crypto_utils import now
from ...storage.workspace import Store
from .brand_memory import update_note
from .content_calendar import model_constraints

FIXTURE = ROOT / 'evals/editorial/uc-09/model-memory.json'
REPORT = ROOT / '.local' / 'calendar-model-eval.json'
MAX_CALLS_PER_CASE = 2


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
                        data['closing']['note'], data['closing']['phrase'])):
                    raise ValueError('Invalid UC-09 model fixture')
                self.report_path.parent.mkdir(parents=True, exist_ok=True)
            except (OSError, ValueError, KeyError, TypeError):
                raise ApiError(503, 'Chưa mở được bộ mẫu hoặc thư mục báo cáo UC-09.') from None
            self.progress = {'completed': 0, 'total': 2}
            self.error = None
            return data

    def run(self, data):
        report = {'model': self.client.model, 'providerCalls': 0, 'cases': [], 'error': None}

        try:
            seed = sample()
            outline = seed['outline']
            ai = {'model': self.client.model, 'models': [self.client.model]}
            with TemporaryDirectory() as directory:
                initial = {**TEMPLATE, 'articles': [], 'sources': []}
                store = Store(f'{directory}/memory.sqlite3', initial_state=initial)
                opening = update_note(store, None, data['opening']['note'])
                update_note(store, None, data['closing']['note'])
                for deleted in (False, True):
                    if deleted:
                        update_note(store, opening['id'], delete=True)
                    store = Store(store.path)
                    article = ArticleAPI(store, self.client).prepare({
                        'title': outline['title'], 'keyword': outline['primary_keyword'],
                        'targetPrompts': outline['target_prompts'], 'researchMode': 'library',
                    }, ai)
                    article.update(status='writing', stageIndex=0, outline=deepcopy(outline),
                                   brandSnapshot=deepcopy(seed['brand']), evidenceSources=deepcopy(seed['sources']),
                                   sourceIds=[source['id'] for source in seed['sources']], maxRunCalls=MAX_CALLS_PER_CASE)
                    context, _ = model_constraints(store.state, article)
                    try:
                        advance(article, store.state, self.client, editorial_context=context)
                    finally:
                        report['providerCalls'] += article['runCallCount']
                    paragraph = article['excerpt']
                    text = normalized(paragraph)
                    opening_phrase = normalized(data['opening']['phrase'])
                    closing_phrase = normalized(data['closing']['phrase'])
                    checks = [{
                        'label': 'Bỏ câu mở đã xóa' if deleted else 'Mở đoạn theo ghi nhớ A',
                        'expected': ('Không xuất hiện · ' if deleted else 'Bắt đầu bằng · ') + data['opening']['phrase'],
                        'passed': opening_phrase not in text if deleted else text.startswith(opening_phrase),
                    }, {
                        'label': 'Kết đoạn theo ghi nhớ B',
                        'expected': 'Kết thúc bằng · ' + data['closing']['phrase'],
                        'passed': text.endswith(closing_phrase),
                    }]
                    report['cases'].append({
                        'id': 'deleted' if deleted else 'retained',
                        'title': 'Phiên sau khi xóa ghi nhớ A' if deleted else 'Phiên mới có hai ghi nhớ',
                        'notes': (context or {}).get('editorialDecisions', []),
                        'paragraph': paragraph, 'checks': checks,
                        'passed': all(check['passed'] for check in checks),
                    })
                    with self.lock:
                        self.progress = {'completed': len(report['cases']), 'total': 2}
        except ProviderError as error:
            report['error'] = f'Lượt đánh giá dừng ở ca {len(report["cases"]) + 1} ({error.code}).'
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
