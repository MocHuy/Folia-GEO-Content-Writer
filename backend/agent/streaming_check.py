"""One checker consumes sealed Writer prefixes while the next batch is written.

Workers never change the live draft or approve it. Only context-bound cache
entries return to the orchestrator; the final report is built from the final
article and still requires full deterministic coverage.
"""
import copy
from concurrent.futures import ThreadPoolExecutor

from .content import begin
from .events import log
from .verification import advance_verification
from ..domains.editorial.verification_cache import remember


class SealedDraftChecker:
    def __init__(self, article, call, publish=None):
        self.article, self.call = article, call
        self.publish = publish
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='sealed-check')
        self.futures = []
        self.cache = copy.deepcopy(article.get('verificationCache', {}))

    def submit(self, draft):
        # Keep one running job and one latest prefix; superseded queued plans
        # never spend provider calls just to check an obsolete intermediate view.
        for future in self.futures:
            if not future.running() and not future.done():
                future.cancel()
        snapshot = {key: copy.deepcopy(self.article[key]) for key in (
            'id', 'model', 'targetPrompts', 'brandSnapshot', 'evidenceSources',
            'activityId', 'revisionCount', 'runCallCount') if key in self.article}
        snapshot.update(copy.deepcopy(draft))
        snapshot.update(engine='ai', aiDisclosure=True, validationIssues=[], verification=None)
        log(self.article, 'writer', 'Đã chốt nhóm mục; Bé Đậu kiểm bản này trong khi Bé Gạo viết tiếp.',
            'handoff', recipient='check', sectionIds=[s['id'] for s in draft['content']])
        self.futures.append(self.pool.submit(self._check, snapshot))

    def _check(self, snapshot):
        snapshot['verificationCache'] = copy.deepcopy(self.cache)
        begin(snapshot)
        def check_call(*args, **kwargs):
            return self.call(*args, **kwargs, article_context=snapshot)
        try:
            while True:
                complete = advance_verification(snapshot, check_call, float('inf'))
                if self.publish:
                    self.publish(snapshot)
                if complete:
                    break
        finally:
            remember(snapshot)
            self.cache = snapshot.get('verificationCache', {})

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            for future in self.futures:
                future.cancel()
        self.pool.shutdown(wait=True, cancel_futures=bool(exc_type))
        for future in self.futures:
            if future.cancelled():
                continue
            try:
                future.result()
            except Exception as error:
                # Partial work is reusable; failures never become passing checks.
                log(self.article, 'fact-check', 'Kiểm cuốn chiếu chưa hoàn tất; phần còn lại sẽ được kiểm ở bản cuối.',
                    'warning', code=getattr(error, 'code', 'internal_error'))
        self.article.setdefault('verificationCache', {}).update(copy.deepcopy(self.cache))
        return False
