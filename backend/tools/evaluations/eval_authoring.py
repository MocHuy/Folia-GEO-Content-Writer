"""Offline UC08 scenarios. Imported by the evaluator, never by runtime agents."""
import copy
import json

from backend.agent.article_text import blocks
from backend.api.errors import ApiError
from backend.security.auth import authorize
from backend.domains.authoring import (
    RefreshDomainError, apply_refresh_proposal, build_refresh_proposal,
    reject_refresh_proposal,
)
from backend.domains.authoring.ai_refresh import generate_refresh
from backend.contracts.llm_contracts import ProviderError


class RefreshFixtureClient:
    """Synthetic edits for contract checks, without a model or network client."""
    model = 'offline-refresh-fixture'

    def __init__(self, invalid=False):
        self.invalid = invalid
        self.calls = 0

    def json(self, **request):
        self.calls += 1
        if self.invalid:
            return {'data': {'invalid': True}}
        selected = json.loads(request['user'])['selected']
        return {'data': {path: {'edits': [{
            'sentence': 1,
            'text': 'Nội dung mẫu được diễn đạt lại để kiểm thử luồng làm mới.',
            'reason': 'Thay đổi giả lập theo yêu cầu kiểm thử.', 'citations': [],
        }]} for path in selected}}


def fixture():
    article = dict(id='uc08-eval', status='published', contentVersion=1,
                   title='Cách pha trà tại nhà', excerpt='Hướng dẫn pha trà.',
                   content=[dict(heading='Chuẩn bị trà', paragraphs=[
                       'Chuẩn bị trà và nước sạch.', 'Làm ấm dụng cụ trước khi pha.',
                   ])], sourceIds=['tea-source'], citations=[], versions=[])
    sources = [dict(id='tea-source', title='Tài liệu pha trà mẫu', origin='web',
                    originalUrl='https://example.org/tea', publishedAt='2026-12-01T00:00:00Z',
                    chunks=[dict(id='tea-chunk', quote='Chuẩn bị trà và nước sạch.')])]
    return article, sources


def ai_proposal(article, sources, scope='selected', client=None):
    return generate_refresh(article, sources, {}, client or RefreshFixtureClient(),
                            scope=scope, selected=['title'], instruction='Diễn đạt lại phần được chọn.')


def evaluate_refresh():
    cases = []

    def record(key, title, expected, check):
        try:
            actual = check()
        except Exception as error:
            # A failed scenario must stay visible and fail npm run eval.
            actual = f'Lỗi kiểm thử: {type(error).__name__}'
        cases.append(dict(id=key, title=title, expected=expected, actual=actual,
                          passed=actual == expected))

    def detect(category):
        article, sources = fixture()
        if category == 'stale_claim':
            article['content'][0]['paragraphs'][0] = 'Tỷ lệ mẫu là 42%.'
            sources[0]['publishedAt'] = '2020-01-01T00:00:00Z'
        else:
            sources[0]['httpStatus'] = 404
        before = copy.deepcopy(article)
        proposal = build_refresh_proposal(article, sources, {}, as_of='2026-12-11T00:00:00Z')
        return 'Phát hiện và giữ nguyên bài' if (
            any(f['category'] == category for f in proposal['findings']) and article == before
        ) else 'Không đúng kỳ vọng'

    def keep():
        article, sources = fixture()
        return build_refresh_proposal(article, sources, {}, as_of='2026-12-11T00:00:00Z')['decision']

    def scoped(scope):
        article, sources = fixture()
        before = copy.deepcopy(article)
        proposal = ai_proposal(article, sources, scope)
        expected = {'title'} if scope == 'selected' else set(dict(blocks(article)))
        locations = {item['location'] for item in proposal['changes']}
        return 'Diff đúng phạm vi, bài giữ nguyên' if (
            locations == expected and article == before and proposal['status'] == 'pending'
        ) else 'Không đúng kỳ vọng'

    def decide(approved):
        article, sources = fixture()
        before = copy.deepcopy(article)
        proposal = ai_proposal(article, sources)
        if not approved:
            reject_refresh_proposal(proposal, actor='fixture-reviewer', reason='Chưa chấp nhận bản mẫu.')
            return 'Từ chối, bài giữ nguyên' if article == before and proposal['status'] == 'rejected' else 'Không đúng kỳ vọng'
        authorize({'role': 'reviewer'}, 'articles/uc08-eval/refresh-approve', 'POST')
        apply_refresh_proposal(article, proposal, actor='fixture-reviewer')
        return 'Lưu bản cũ, tăng phiên bản, chờ duyệt lại' if (
            article['title'] == proposal['changes'][0]['after']
            and article['content'] == before['content']
            and article['contentVersion'] == before['contentVersion'] + 1
            and article['versions'][-1]['title'] == before['title']
            and article['status'] == 'review'
        ) else 'Không đúng kỳ vọng'

    def writer_guard():
        authorize({'role': 'writer'}, 'articles/uc08-eval/refresh', 'POST')
        try:
            authorize({'role': 'writer'}, 'articles/uc08-eval/refresh-approve', 'POST')
        except ApiError as error:
            return 'Writer gửi được, tự duyệt bị chặn' if error.status == 403 else 'Sai mã lỗi'
        return 'Không chặn tự duyệt'

    def stale():
        article, sources = fixture()
        proposal = ai_proposal(article, sources)
        article['title'] = 'Tiêu đề đã được sửa sau khi tạo đề xuất'
        before = copy.deepcopy(article)
        try:
            apply_refresh_proposal(article, proposal)
        except RefreshDomainError as error:
            if error.code == 'stale_proposal' and article == before:
                return 'Chặn đề xuất cũ, không ghi đè bài'
        return 'Không đúng kỳ vọng'

    def invalid_model():
        article, sources = fixture()
        before = copy.deepcopy(article)
        client = RefreshFixtureClient(invalid=True)
        try:
            ai_proposal(article, sources, client=client)
        except ProviderError as error:
            if error.code == 'invalid_output' and client.calls == 3 and article == before:
                return 'Dừng sau 3 lần, bài giữ nguyên'
        return 'Không đúng kỳ vọng'

    def missing_evidence():
        article, _ = fixture()
        before = copy.deepcopy(article)
        client = RefreshFixtureClient()
        try:
            ai_proposal(article, [], client=client)
        except RefreshDomainError:
            if client.calls == 0 and article == before:
                return 'Chặn trước khi gọi model giả lập'
        return 'Không đúng kỳ vọng'

    def source_version(approved):
        from backend.domains.knowledge.article_sources import attach
        from backend.domains.knowledge.source_retrieval import snapshot
        article, _ = fixture()
        old = snapshot(dict(id='tea-source', origin='web', title='Nguồn mẫu',
                            originalUrl='https://example.org/tea', content='Nội dung nguồn cũ.'))
        fresh = snapshot({**{k: v for k, v in old.items() if k not in ('snapshotId', 'chunks', 'contentHash')},
                          'content': 'Nội dung nguồn mới.'})
        attach(article, old)
        before = copy.deepcopy(article)
        proposal = ai_proposal(article, [fresh])
        proposal['additionalSources'] = [fresh]
        if not approved:
            reject_refresh_proposal(proposal, reason='Chưa duyệt nguồn mới.')
            return 'Bài và nguồn giữ nguyên' if article == before else 'Không đúng kỳ vọng'
        if article != before:
            return 'Thay bài trước khi duyệt'
        apply_refresh_proposal(article, proposal)
        return 'Nguồn mới được gắn, snapshot cũ được lưu' if (
            article['articleSources'][0]['snapshotId'] == fresh['snapshotId']
            and article['versions'][-1]['articleSources'] == before['articleSources']
            and article['evidenceHistory'][0]['snapshotId'] == old['snapshotId']
        ) else 'Không đúng kỳ vọng'

    record('uc08-stale', 'Phát hiện số liệu cũ', 'Phát hiện và giữ nguyên bài', lambda: detect('stale_claim'))
    record('uc08-link', 'Phát hiện liên kết lỗi từ metadata mẫu', 'Phát hiện và giữ nguyên bài', lambda: detect('broken_link'))
    record('uc08-keep', 'Giữ bài chưa có dấu hiệu cần cập nhật', 'keep', keep)
    for scope, title in [('selected', 'Làm mới phần được chọn'), ('all', 'Làm mới toàn bài')]:
        record(f'uc08-{scope}', title, 'Diff đúng phạm vi, bài giữ nguyên', lambda scope=scope: scoped(scope))
    record('uc08-writer', 'Quyền gửi và duyệt của writer', 'Writer gửi được, tự duyệt bị chặn', writer_guard)
    record('uc08-approve', 'Reviewer duyệt và lưu phiên bản', 'Lưu bản cũ, tăng phiên bản, chờ duyệt lại', lambda: decide(True))
    record('uc08-reject', 'Reviewer từ chối', 'Từ chối, bài giữ nguyên', lambda: decide(False))
    record('uc08-conflict', 'Bài đổi sau khi tạo đề xuất', 'Chặn đề xuất cũ, không ghi đè bài', stale)
    record('uc08-invalid', 'Đầu ra giả lập sai cấu trúc', 'Dừng sau 3 lần, bài giữ nguyên', invalid_model)
    record('uc08-no-evidence', 'Thiếu bằng chứng an toàn', 'Chặn trước khi gọi model giả lập', missing_evidence)
    record('uc08-source-approve', 'Duyệt snapshot nguồn mới', 'Nguồn mới được gắn, snapshot cũ được lưu', lambda: source_version(True))
    record('uc08-source-reject', 'Từ chối nguồn của bản làm mới', 'Bài và nguồn giữ nguyên', lambda: source_version(False))
    return dict(mode='offline-fixture-contracts', providerCalls=0, passed=sum(c['passed'] for c in cases),
                total=len(cases), cases=cases)
