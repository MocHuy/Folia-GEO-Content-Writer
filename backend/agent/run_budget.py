"""Server-owned call limits for an article run."""

DEFAULT_RUN_CALLS = 50
LEGACY_RUN_CALLS = 24

STAGE_LIMITS = {'discovery': 30, 'metadata': 90, 'research': 120, 'writing': 50, 'verification': 60}


def budget_stage(node, name=''):
    if name in {'source_identity', 'source_topics'}:
        return 'metadata'
    if name == 'source_usage':
        return 'discovery'
    if node in {'outline', 'writer', 'editor'}:
        return 'writing'
    if node in {'claim-extraction', 'fact-check'}:
        return 'verification'
    return 'research'


def reserve(article, stage):
    from backend.provider import ProviderError
    ledger = article.setdefault('stageBudgets', {}).setdefault(stage, {
        'limit': STAGE_LIMITS[stage], 'calls': 0, 'retries': 0, 'fallbacks': 0})
    article['budgetStage'] = stage
    if ledger['calls'] >= ledger['limit']:
        raise ProviderError('run_budget', 'Đã hết lượt AI của giai đoạn. Bấm Chạy tiếp để tiếp tục.')
    ledger['calls'] += 1
    article['runCallCount'] = article.get('runCallCount', 0) + 1
