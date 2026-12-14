import copy

import pytest

from backend.domains.knowledge.article_categories import classify_article_topic
from backend.contracts.llm_contracts import ProviderError


def article():
    return {'title': 'Sống xanh và giảm rác thải nhựa', 'excerpt': 'Thói quen hằng ngày.',
        'content': [{'heading': 'Giảm nhựa dùng một lần', 'paragraphs': ['Dùng bình nước cá nhân.']}],
        'runId': 'run-1', 'status': 'writing', 'trace': []}


def test_auto_classifies_actual_draft_once_and_refreshes_after_content_change():
    a = article()
    calls = []
    def classify(node, system, payload, schema, name, max_tokens):
        calls.append(payload)
        assert name == 'article_categories' and node == 'article-categories'
        assert set(payload) == {'title', 'targetPrompts'}
        assert 'source' not in payload
        return {'categories': ['môi_trường', 'lối_sống']}
    classify_article_topic(a, classify, remaining_calls=10)
    assert a['categories'] == ['môi_trường', 'lối_sống']
    assert a['categoryAssignment']['status'] == 'applied'
    classify_article_topic(a, classify, remaining_calls=10)
    assert len(calls) == 1
    a['content'][0]['paragraphs'].append('Một ý mới trong bản thảo.')
    classify_article_topic(a, classify, remaining_calls=10)
    assert len(calls) == 1
    a['title'] = 'New topic'
    classify_article_topic(a, classify, remaining_calls=10)
    assert len(calls) == 2


@pytest.mark.parametrize('existing', [
    {'categories': ['giáo_dục']},
    {'categories': [], 'categoryAssignment': {'mode': 'manual', 'status': 'applied'}},
    {'categories': ['giáo_dục'], 'categoryAssignment': {'mode': 'manual', 'status': 'applied'}},
])
def test_manual_and_legacy_choices_are_never_overwritten(existing):
    a = {**article(), **existing}
    before = copy.deepcopy(a)
    classify_article_topic(a, lambda *args: pytest.fail('Must not call LLM'))
    assert a == before


@pytest.mark.parametrize('result', [{'categories': ['unknown_label']}, {'categories': []}, {'categories': ['môi_trường', 'môi_trường']}])
def test_invalid_model_labels_are_not_saved_or_allowed_to_stop_draft(result):
    a = article()
    classify_article_topic(a, lambda *args: result)
    assert not a.get('categories')
    assert a['categoryAssignment']['status'] == 'failed'
    assert a['status'] == 'writing' and a['content']


def test_provider_failure_and_low_budget_keep_draft_intact():
    def failing(*args):
        raise ProviderError('connection', 'provider offline')
    a = article()
    classify_article_topic(a, failing)
    assert a['categoryAssignment']['status'] == 'failed'
    assert a['content'] and a['status'] == 'writing'
    b = article()
    classify_article_topic(b, lambda *args: pytest.fail('No optional calls near budget cap'), remaining_calls=2)
    assert b['categoryAssignment']['status'] == 'deferred'


def test_unexpected_classifier_error_keeps_completed_draft():
    a = article()
    def broken(*args):
        raise KeyError('unexpected response shape')
    classify_article_topic(a, broken)
    assert a['categoryAssignment']['code'] == 'classification_error'
    assert a['content'] and a['status'] == 'writing'


def test_writer_does_not_classify_after_finishing(monkeypatch):
    from backend.agent.workflow import advance
    from backend.tools.demos.n4_demo import run_demo, FixtureClient
    a = run_demo()
    a.update(stageIndex=0, status='writing', runCallCount=0, maxRunCalls=24)
    a.pop('categories', None)
    a.pop('categoryAssignment', None)
    names = []
    class Client(FixtureClient):
        def for_model(self, model): return self
        def json(self, **request):
            names.append(request['name'])
            assert request['name'] == 'article_categories'
            return {'data': {'categories': ['lối_sống']}, 'model': 'offline-fixture', 'usage': {}}
    monkeypatch.setattr('backend.agent.workflow.write_article', lambda a, call, **kw: a.update(content=article()['content']))
    monkeypatch.setattr('backend.agent.workflow.validate_article', lambda *a: {
        'wordCount': 900, 'issues': [], 'similarity': {'ratio': 0}})
    advance(a, {'sources': a['evidenceSources'], 'articles': []}, Client())
    assert names == []
    assert 'categories' not in a and a['stageIndex'] == 1


def test_partial_writer_failure_never_classifies_a_partial_draft(monkeypatch):
    from backend.agent.workflow import advance
    from backend.tools.demos.n4_demo import run_demo, FixtureClient
    a = run_demo()
    a.update(stageIndex=0, status='writing', runCallCount=0, maxRunCalls=24)
    class Client(FixtureClient):
        def for_model(self, model): return self
        def json(self, **request): pytest.fail('Classification must wait for complete draft')
    def partial(*args, **kwargs):
        raise ProviderError('timeout_read', 'Writer did not finish')
    monkeypatch.setattr('backend.agent.workflow.write_article', partial)
    with pytest.raises(ProviderError):
        advance(a, {'sources': a['evidenceSources'], 'articles': []}, Client())
    assert 'categoryAssignment' not in a


def test_verification_does_not_run_article_classification(monkeypatch):
    from backend.agent.workflow import advance
    from backend.tools.demos.n4_demo import run_demo, FixtureClient
    a = run_demo()
    a.update(stageIndex=1, status='checking', runCallCount=0, maxRunCalls=24)
    a.pop('categories', None)
    a.pop('categoryAssignment', None)
    calls = []
    class Client(FixtureClient):
        def for_model(self, model): return self
        def json(self, **request):
            calls.append(request['name'])
            return {'data': {'categories': ['lối_sống']}, 'model': 'offline-fixture', 'usage': {}}
    monkeypatch.setattr('backend.agent.workflow.advance_verification', lambda *args: False)
    state = {'sources': a['evidenceSources'], 'articles': []}
    advance(a, state, Client())
    advance(a, state, Client())
    assert calls == [] and 'categories' not in a


def test_title_is_classified_before_outline_without_a_draft(monkeypatch):
    from backend.agent.workflow import advance
    from backend.tools.demos.n4_demo import run_demo, FixtureClient
    a = run_demo()
    a.update(stageIndex=-2, status='researching', runCallCount=0, maxRunCalls=24, content=[])
    a.pop('categories', None)
    a.pop('categoryAssignment', None)
    order = []
    class Client(FixtureClient):
        def for_model(self, model): return self
        def json(self, **request):
            order.append(request['name'])
            return {'data': {'categories': ['lối_sống']}, 'model': 'offline-fixture', 'usage': {}}
    def outline(article, *args, **kwargs):
        assert article['categories'] == ['lối_sống']
        order.append('outline')
    monkeypatch.setattr('backend.agent.workflow.outline_article', outline)
    advance(a, {'sources': [], 'articles': []}, Client())
    assert order == ['article_categories', 'outline']



def test_phone_durability_classification_has_industry_scope_and_two_label_cap():
    a = {**article(), 'title': 'XPERIA bền bỉ và chống va đập tốt hơn điện thoại phổ thông thế nào'}
    def classify(node, system, payload, schema, name, max_tokens):
        assert 'ô_tô_xe_máy' in system and 'actual vehicle content' in system
        assert schema['properties']['categories']['maxItems'] == 2
        return {'categories': ['công_nghệ']}
    classify_article_topic(a, classify)
    assert a['categories'] == ['công_nghệ']
    a['title'] += '?'
    classify_article_topic(a, lambda *args: {'categories': ['công_nghệ', 'ô_tô_xe_máy', 'lối_sống']})
    assert a['categoryAssignment']['status'] == 'failed'
    assert a['categories'] == ['công_nghệ']
