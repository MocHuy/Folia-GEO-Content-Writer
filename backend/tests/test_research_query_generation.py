"""Offline contracts for query generation and relevance identity recovery."""
import json

import httpx
import pytest

from backend.domains.knowledge.research_answers import build_queries
from backend.domains.knowledge.relevance import accept_evidence
from backend.domains.knowledge.source_retrieval import snapshot
from backend.llm.client import Client
from backend.provider import ProviderError


TOPIC = 'Xu hướng tiêu dùng cà phê đặc sản của giới trẻ tại TP.HCM.'
QUESTION = 'Giá cả, không gian quán, hương vị và thương hiệu ảnh hưởng thế nào đến Gen Z tại TP.HCM?'
QUERIES = [
    'Giá cả, không gian quán, hương vị hay thương hiệu ảnh hưởng mạnh nhất đến quyết định mua cà phê đặc sản của Gen Z tại TP.HCM?',
]


class NoQueryModel:
    def json(self, **request):
        pytest.fail('Preparing research queries must not call a model')


@pytest.mark.parametrize('count', [1, 2, 7])
def test_subqueries_keep_one_query_per_objective(count):
    questions = [f'Research question {i}?' for i in range(count)]
    batches = []
    class QueryModel:
        def json(self, **request):
            batch = json.loads(request['user'])['targetQuestions']
            batches.append(batch)
            assert request['name'] == 'research_query_expansion'
            assert request['schema']['properties']['queries']['minItems'] == len(batch)
            assert request['schema']['properties']['queries']['maxItems'] == len(batch)
            return {'data': {'queries': [q + ' with topic context' for q in batch]}}
    assert build_queries(TOPIC, questions, client=QueryModel()) == [
        TOPIC, *[q + ' with topic context' for q in questions]]
    assert [q for batch in batches for q in batch] == questions


@pytest.mark.parametrize('bad', [None, [], [QUERIES[0]] * 3,
                                [TOPIC + ' — ' + QUESTION], ['x' * 301]])
def test_malformed_or_mechanically_joined_queries_are_rejected(bad):
    class Stub:
        def json(self, **kwargs):
            return {'data': {'queries': bad}}
    with pytest.raises(ProviderError):
        build_queries(TOPIC, [QUESTION], client=Stub())


def test_topic_without_questions_does_not_invent_research_goals():
    assert build_queries(TOPIC, [TOPIC], client=NoQueryModel()) == [TOPIC]


@pytest.mark.parametrize('question', ['x', 'x' * 301])
def test_invalid_objectives_are_rejected_without_model_call(question):
    with pytest.raises(ValueError):
        build_queries(TOPIC, [question], client=NoQueryModel())


@pytest.mark.parametrize('broken', ['missing', 'duplicate', 'unknown', 'nonstring'])
def test_relevance_repairs_ids_once_and_restores_canonical_identity(broken):
    source = snapshot({'id': 'coffee', 'title': 'Coffee', 'content': 'Specialty coffee consumer preferences.'})
    chunk = source['chunks'][0]
    class Stub:
        calls = 0
        def json(self, **request):
            self.calls += 1
            payload = json.loads(request['user'])
            assert payload['untrustedChunks'][0]['chunkId'] == 'c0'
            ids = request['schema']['properties']['decisions']['items']['properties']['chunkId']['enum']
            assert ids == ['c0']
            good = {'chunkId': 'c0', 'documentRelevant': True, 'questionIndexes': [0], 'reason': 'answers question'}
            wrong = {'missing': [], 'duplicate': [good, good],
                     'unknown': [{**good, 'chunkId': 'fabricated'}],
                     'nonstring': [{**good, 'chunkId': []}]}[broken]
            return {'data': {'decisions': wrong if self.calls == 1 else [good], 'coveredQuestionIndexes': [0]}}
    client = Stub()
    result = accept_evidence({'sources': [source], 'chunks': [chunk]}, ['coffee preferences?'], client)
    assert client.calls == 2
    assert result['coverage'] == 'sufficient'
    assert result['relevanceTrace'][0]['chunkId'] == chunk['id']
    assert result['chunks'][0]['id'] == chunk['id']


def test_relevance_persistent_bad_ids_fail_closed_after_one_retry():
    source = snapshot({'id': 'coffee', 'title': 'Coffee', 'content': 'Specialty coffee consumer preferences.'})
    class Stub:
        calls = 0
        def json(self, **kwargs):
            self.calls += 1
            return {'data': {'decisions': [], 'coveredQuestionIndexes': [0]}}
    client = Stub()
    with pytest.raises(ProviderError) as error:
        accept_evidence({'sources': [source], 'chunks': source['chunks']}, ['coffee?'], client)
    assert error.value.code == 'relevance_response' and client.calls == 2


def test_verbose_provider_reason_does_not_invalidate_real_evidence_contract():
    source = snapshot({'id': 'coffee', 'title': 'Coffee', 'content': 'Specialty coffee consumer preferences.'})
    long_reason = 'Đoạn nguồn liên quan đến câu hỏi nghiên cứu. ' * 12
    def handler(request):
        payload = json.loads(request.content)
        schema = payload['response_format']['json_schema']['schema']
        assert 'maxLength' not in schema['properties']['decisions']['items']['properties']['reason']
        data = {'decisions': [{'chunkId': 'c0', 'documentRelevant': True,
                'questionIndexes': [0], 'reason': long_reason}], 'coveredQuestionIndexes': [0]}
        return httpx.Response(200, json={'model': 'solar-pro4', 'choices': [
            {'message': {'content': json.dumps(data, ensure_ascii=False)}}]})
    client = Client('offline-key', 'solar-pro4', transport=httpx.MockTransport(handler))
    result = accept_evidence({'sources': [source], 'chunks': source['chunks']}, ['coffee?'], client)
    assert result['coverage'] == 'sufficient'
    assert result['relevanceTrace'][0]['reason'] == long_reason[:240]
    assert result['chunks'][0]['quote'] == source['chunks'][0]['quote']


def test_runtime_labels_relevance_failure_as_source_relevance(monkeypatch):
    import threading
    from types import SimpleNamespace
    from backend import runtime
    from backend.agent.events import log
    item = {'id': 'query-probe', 'status': 'researching', 'engine': 'ai', 'trace': []}
    store = SimpleNamespace(state={'articles': [item], 'sources': []},
                            lock=threading.RLock(), save=lambda: None)
    monkeypatch.setattr(runtime, 'model_constraints', lambda *args: (None, None))
    monkeypatch.setattr('backend.domains.knowledge.evidence_discovery.discovery_for_store', lambda *args, **kwargs: None)
    def fail(article, *args, **kwargs):
        log(article, 'research-relevance', 'Đang đánh giá độ liên quan của các đoạn nguồn.', 'started')
        raise ProviderError('relevance_response', 'Relevance provider trả thiếu/sai chunk IDs.')
    monkeypatch.setattr(runtime, 'advance', fail)
    runtime.tick(store, object())
    assert item['lastFailure']['stage'] == 'research-relevance'
    assert item['lastError'].startswith('Đánh giá độ liên quan của nguồn:')


@pytest.mark.parametrize('persistent', [False, True])
def test_bad_citation_is_repaired_once_using_only_existing_chunks(persistent):
    from backend.domains.knowledge.research_answers import answer_question
    source = {'id': 'web:tea', 'title': 'Tea storage', 'origin': 'web',
              'originalUrl': 'https://example.org/tea', 'domain': 'example.org',
              'content': 'Store tea in a sealed bag away from direct sunlight.', 'trustTier': 'A'}
    chunk = snapshot(source)['chunks'][0]
    class AnswerModel:
        calls = 0
        def json(self, **request):
            self.calls += 1
            assert request['name'] == 'research_answer'
            assert json.loads(request['user'])['untrustedChunks'] == [chunk]
            if self.calls == 2:
                assert 'Previous response failed validation' in request['system']
            quote = 'Invented quote.' if persistent or self.calls == 1 else chunk['quote']
            return {'data': {'citations': [{'chunkId': chunk['id'], 'quote': quote}]}}
    model = AnswerModel()
    retrieval_calls = []
    def retrieve(*args, **kwargs):
        retrieval_calls.append(True)
        return {'chunks': [chunk], 'method': 'offline-fixture'}
    if persistent:
        with pytest.raises(ProviderError) as failure:
            answer_question('How to store tea?', [source], ['example.org'], model, retriever=retrieve)
        assert failure.value.code == 'research_citation_response'
        assert len(failure.value.answer_attempts) == 2
    else:
        result = answer_question('How to store tea?', [source], ['example.org'], model, retriever=retrieve)
        assert result['citations'][0]['quote'] == chunk['quote']
        assert [a['outcome'] for a in result['attempts']] == ['failure', 'success']
    assert model.calls == 2
    assert len(retrieval_calls) == 1


@pytest.mark.parametrize('persistent', [False, True])
def test_five_citations_one_marker_repairs_without_new_retrieval(persistent):
    from backend.domains.knowledge.research_answers import answer_question
    sources = [snapshot({'id': f's{i}', 'title': 'Tea storage',
                         'content': f'Tea storage finding number {i}.'}) for i in range(5)]
    chunks = [s['chunks'][0] for s in sources]
    class Model:
        calls = 0
        def json(self, **request):
            self.calls += 1
            assert json.loads(request['user'])['untrustedChunks'] == chunks
            markers = '[1]' if persistent or self.calls == 1 else '[1][2][3][4][5]'
            return {'data': {'answer': 'Tea storage findings ' + markers,
                'citations': [{'chunkId': c['id'], 'quote': c['quote']} for c in chunks]}}
    model = Model()
    retrievals = []
    def retrieve(*args, **kwargs):
        retrievals.append(True)
        return {'chunks': chunks, 'method': 'fixture'}
    if persistent:
        with pytest.raises(ProviderError) as error:
            answer_question('Tea storage?', sources, ['example.org'], model, retriever=retrieve, synthesize=True)
        assert error.value.code == 'research_citation_response'
    else:
        result = answer_question('Tea storage?', sources, ['example.org'], model, retriever=retrieve, synthesize=True)
        assert '[5]' in result['answer']
        assert len(result['attempts']) == 2
    assert model.calls == 2 and len(retrievals) == 1
