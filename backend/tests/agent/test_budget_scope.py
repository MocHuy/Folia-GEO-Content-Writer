"""UC2/UC4 stage budgets must not replace main's Writer/Editor ceiling."""
import pytest

from backend.agent.run_budget import STAGE_LIMITS, reserve
from backend.agent.workflow import advance
from backend.contracts.llm_contracts import ProviderError


@pytest.mark.parametrize('stage', ['research', 'verification', 'metadata', 'discovery'])
def test_knowledge_budget_is_independent_of_legacy_ceiling(stage):
    article = {'runCallCount': 100, 'maxRunCalls': 24}
    reserve(article, stage)
    assert article['runCallCount'] == 101
    assert article['stageBudgets'][stage]['calls'] == 1
    article['stageBudgets'][stage]['calls'] = STAGE_LIMITS[stage]
    with pytest.raises(ProviderError, match='Đã hết lượt AI'):
        reserve(article, stage)


@pytest.mark.parametrize('ceiling', [24, 3])
def test_writing_preserves_shared_main_ceiling_without_stage_ledger(ceiling):
    article = {'runCallCount': ceiling - 1, 'maxRunCalls': ceiling}
    reserve(article, 'writing')
    assert article['runCallCount'] == ceiling
    assert 'stageBudgets' not in article
    assert 'writing' not in STAGE_LIMITS
    with pytest.raises(ProviderError, match='Đã chạm giới hạn'):
        reserve(article, 'writing')
    assert article['runCallCount'] == ceiling


class NoCalls:
    model = 'offline'

    def for_model(self, model):
        return self

    def json(self, **kwargs):
        raise AssertionError('An exhausted main budget must not call a provider')


def test_editor_exhaustion_keeps_main_review_behavior():
    article = {'model': 'offline', 'runCallCount': 24, 'stageIndex': 2,
               'writerContractVersion': 1}
    advance(article, {}, NoCalls())
    assert article['status'] == 'review'
    assert article['progress'] == 100
    assert article['lastError'] == 'Hết ngân sách trước khi hoàn tất Editor toàn bài.'


def test_knowledge_stage_calls_do_not_exhaust_writing_ceiling():
    article = {'runCallCount': 0, 'maxRunCalls': 24}
    for _ in range(26):
        reserve(article, 'metadata')
    for _ in range(5):
        reserve(article, 'research')
    assert article['runCallCount'] == 31
    for _ in range(24):
        reserve(article, 'writing')
    assert article['runCallCount'] == 55
    with pytest.raises(ProviderError, match='Đã chạm giới hạn'):
        reserve(article, 'writing')


def test_outline_stage_runs_after_more_than_24_knowledge_calls(monkeypatch):
    called = []
    monkeypatch.setattr('backend.agent.workflow.outline_article', lambda a, call, topic: (
        called.append(topic),
        call('outline', 'sys', {'topic': topic}, {'type': 'object'}, 'geo_outline', 100),
    ))

    class OutlineStub:
        model = 'offline'

        def for_model(self, model):
            return self

        def json(self, **kwargs):
            return {'data': {}, 'model': self.model, 'usage': {}}

    article = {
        'title': 'Chủ đề kiểm thử',
        'model': 'offline',
        'stageIndex': -2,
        'categories': ['công_nghệ'],
        'runCallCount': 31,
        'stageBudgets': {
            'metadata': {'calls': 26, 'limit': 90, 'retries': 0, 'fallbacks': 0},
            'research': {'calls': 5, 'limit': 120, 'retries': 0, 'fallbacks': 0},
        },
        'trace': [],
    }
    advance(article, {}, OutlineStub())
    assert called == ['Chủ đề kiểm thử']
    assert article['stageIndex'] == 0
    assert article['status'] == 'writing'
    assert article['runCallCount'] == 32
