import json
from types import SimpleNamespace

import pytest

from backend.domains.knowledge.relevance import select_fast
from backend.provider import ProviderError
from backend.tests.test_uc2_pipeline import doc


def test_one_call_selects_small_support_set_without_padding():
    sources = [doc(str(i), ('Evidence ' + str(i) + ' ') * 30) for i in range(6)]
    chunks = [s['chunks'][0] for s in sources]
    calls = []
    def judge(**request):
        calls.append(request)
        payload = json.loads(request['user'])
        return {'data': {'labels': [{'id': c['id'], 'questions': [i % 2]} for i, c in enumerate(payload['chunks'])],
                         'answers': [{'question': i, 'support': [f'c{i}'], 'sufficient': True, 'reason': 'supported'} for i in range(2)]}}
    result = select_fast({'sources': sources, 'chunks': chunks}, ['q1', 'q2'], SimpleNamespace(json=judge))
    assert len(calls) == 1
    assert len(result['chunks']) == 2
    assert result['coverage'] == 'sufficient'
    assert result['chunks'][0]['quote'] == chunks[0]['quote']
    assert len(result['sources']) == 2


def test_empty_support_cannot_be_sufficient():
    source = doc('a', 'Evidence for question. ' * 30)
    client = SimpleNamespace(json=lambda **kw: {'data': {
        'labels': [{'id': 'c0', 'questions': []}],
        'answers': [{'question': 0, 'support': [], 'sufficient': True, 'reason': 'empty'}]}})
    result = select_fast({'sources': [source], 'chunks': source['chunks'][:1]}, ['q'], client)
    assert result['coverage'] == 'insufficient'


def test_attach_does_not_expand_retrieval_selection():
    from backend.domains.knowledge.article_sources import attach
    first = doc('first', 'First evidence. ' * 30)
    extra = doc('extra', 'Extra candidate. ' * 30)
    selected = [first]
    article = {'id': 'article', 'evidenceSources': selected, 'articleSources': []}
    attach(article, extra)
    assert selected == [first]
    assert len(article['evidenceSources']) == 2


def test_oversized_quotes_are_excluded_before_judgment():
    source = doc('a', 'Evidence. ' * 30)
    chunk = {**source['chunks'][0], 'quote': 'x' * 5000}
    def unexpected(**kwargs):
        raise AssertionError('Oversized evidence must not reach the model')
    result = select_fast({'sources': [source], 'chunks': [chunk]}, ['q'], SimpleNamespace(json=unexpected))
    assert result['sources'] == []


def test_wrong_question_support_is_rejected_without_retry():
    source = doc('a', 'Evidence for question. ' * 30)
    client = SimpleNamespace(json=lambda **kw: {'data': {
        'labels': [{'id': 'c0', 'questions': []}],
        'answers': [{'question': 0, 'support': ['c0'], 'sufficient': True, 'reason': 'wrong'}]}})
    with pytest.raises(ProviderError):
        select_fast({'sources': [source], 'chunks': source['chunks'][:1]}, ['q'], client)
