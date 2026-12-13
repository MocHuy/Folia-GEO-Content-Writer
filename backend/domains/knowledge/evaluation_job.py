"""Admin-triggered hybrid evaluation with isolated reports and bounded concurrency."""
import json
import threading
import time
from backend.paths import ROOT
from backend.api.errors import ApiError
from .evaluation import evaluate_knowledge, policy_fingerprint
from .retrieval.provider import EmbeddingProviderFactory


class KnowledgeEvaluationJob:
    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.error = None
        self.directory = ROOT / '.local/knowledge-evaluation'

    def reserve(self):
        with self.lock:
            if self.running:
                raise ApiError(409, 'Đánh giá nguồn đang chạy.')
            self.running, self.error = True, None

    def run(self):
        try:
            provider = EmbeddingProviderFactory.create()
            report = evaluate_knowledge(provider=provider, method='hybrid')
            self.directory.mkdir(parents=True, exist_ok=True)
            data = json.dumps(report, ensure_ascii=False, indent=2)
            (self.directory / f'hybrid-{time.time_ns()}.json').write_text(data, encoding='utf-8')
            pending = self.directory / 'hybrid.pending'
            pending.write_text(data, encoding='utf-8')
            pending.replace(self.directory / 'hybrid.json')
        except Exception as error:
            self.error = str(error)
        finally:
            self.running = False

    def status(self):
        path = self.directory / 'hybrid.json'
        offline = self.directory / 'offline.json'
        report = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
        stale = bool(report and report.get('policyHash') != policy_fingerprint())
        return dict(running=self.running, error=self.error,
                    reportStale=stale,
                    offline=json.loads(offline.read_text(encoding='utf-8')) if offline.exists() else None,
                    report=None if stale else report)
