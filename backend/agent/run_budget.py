"""Server-owned call limits for an article run."""

DEFAULT_RUN_CALLS = 24
LEGACY_RUN_CALLS = 24

STAGE_LIMITS = {'discovery': 30, 'metadata': 90, 'research': 120, 'verification': 180}


def budget_stage(node, name=''):
    if name in {'source_identity', 'source_topics'}:
        return 'metadata'
    if name == 'source_usage':
        return 'discovery'
    if name == 'geo_research_brief':
        return 'research'
    if node in {'outline', 'writer', 'editor', 'supervisor'}:
        return 'writing'
    if node in {'claim-extraction', 'fact-check'}:
        return 'verification'
    return 'research'


def non_stage_calls(article):
    staged = sum(
        ledger.get('calls', 0)
        for name, ledger in (article.get('stageBudgets') or {}).items()
        if name in STAGE_LIMITS and isinstance(ledger, dict)
    )
    return max(0, article.get('runCallCount', 0) - staged)


def legacy_ceiling(article):
    value = article.get('maxRunCalls')
    return DEFAULT_RUN_CALLS if value is None else value


def reserve(article, stage):
    from backend.contracts.llm_contracts import ProviderError
    if stage not in STAGE_LIMITS:
        article['budgetStage'] = stage
        if non_stage_calls(article) >= legacy_ceiling(article):
            raise ProviderError('run_budget', 'Đã chạm giới hạn lời gọi AI của lần chạy này.')
        article['runCallCount'] = article.get('runCallCount', 0) + 1
        return
    ledger = article.setdefault('stageBudgets', {}).setdefault(stage, {
        'limit': STAGE_LIMITS[stage], 'calls': 0, 'retries': 0, 'fallbacks': 0})
    article['budgetStage'] = stage
    if ledger['calls'] >= ledger['limit']:
        raise ProviderError('run_budget', 'Đã hết lượt AI của giai đoạn. Bấm Chạy tiếp để tiếp tục.')
    ledger['calls'] += 1
    article['runCallCount'] = article.get('runCallCount', 0) + 1
