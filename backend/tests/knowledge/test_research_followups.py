from types import SimpleNamespace

import httpx

from backend.domains.knowledge.discovery import SafeBrowsing
from backend.domains.knowledge.research import ResearchService


def test_final_coverage_judges_selected_context_after_source_cap():
    import json
    from backend.domains.knowledge.relevance import accept_evidence
    from backend.tests.knowledge.test_uc2_pipeline import doc, Judge
    sources = [doc(str(i), ('Evidence for the question. ' + str(i)) * 15) for i in range(7)]
    judge = Judge([s['id'] for s in sources])
    result = accept_evidence({'sources': sources, 'chunks': [s['chunks'][0] for s in sources]},
                             ['question'], judge, max_sources=5, top_k=5)
    assert len(result['sources']) == 5
    assert len(result['chunks']) == 5
    assert result['coverage'] == 'sufficient'
    final_context = json.loads(judge.calls[-1]['user'])['untrustedChunks']
    assert len(final_context) == 5
    assert sum(e['accepted'] and not e['selected'] for e in result['candidateRelevanceTrace']) == 2


def test_followups_continue_until_collection_target_or_queries_exhausted(monkeypatch):
    service = ResearchService('fake', domains=['example.com'])
    searches = []
    def search(query, **kwargs):
        searches.append(query)
        return {'sources': [], 'skipped': [], 'resultCount': 1}
    def retrieve(*args, **kwargs):
        complete = len(searches) >= 3
        return {'sources': [], 'coverage': 'sufficient' if complete else 'insufficient',
                'missingQuestions': [] if complete else ['income', 'work']}
    monkeypatch.setattr(service, 'search', search)
    monkeypatch.setattr(service, 'retrieve', retrieve)
    client = SimpleNamespace(json=lambda **kwargs: {'data': {'queries': ['income evidence', 'work evidence']}})
    result = service.search_topic('topic', queries=['income', 'work'], client=client)
    assert searches == ['income', 'work', 'income evidence', 'work evidence']
    assert result['stopReason'] == 'search_plan_exhausted'
    assert result['budget']['searches'] == 4
    assert result['budget']['collectionTargetMet'] is False


def test_safety_reuses_only_same_url_and_expires(monkeypatch):
    requests = []
    timer = [100.0]
    monkeypatch.setattr('backend.domains.knowledge.discovery.time.monotonic', lambda: timer[0])
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={})
    safety = SafeBrowsing('fake', httpx.MockTransport(handler))
    safety.check('https://example.com/a')
    safety.check('https://example.com/a')
    assert len(requests) == 1
    safety.check('https://example.com/b')
    assert len(requests) == 2
    timer[0] += 301
    safety.check('https://example.com/a')
    assert len(requests) == 3
