"""UC2/UC4 stage budgets must not replace main's Writer/Editor ceiling."""
import pytest

from backend.agent.run_budget import STAGE_LIMITS, reserve
from backend.agent.workflow import advance
from backend.provider import ProviderError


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
