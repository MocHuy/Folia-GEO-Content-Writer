"""Frozen-corpus evaluators. Gold is used only after prediction, never as evidence."""
import copy
import re
import hashlib
from .eval_corpus import load_uc02, load_uc04
from .source_retrieval import inspect_text
from .retrieval_service import filter_safe_sources
from .retrieval.service import RetrievalService
from .retrieval.provider import MockEmbeddingProvider
from .retrieval.schemas import RetrievalOptions
from .checker_retrieval import TransientVectors
from .evidence_policy import adjudicate_evidence
from backend.shared.crypto_utils import digest
from backend.paths import ROOT


def policy_fingerprint():
    return hashlib.sha256((ROOT / 'backend/agent/evidence_policy.py').read_bytes()).hexdigest()


def _summarize_groups(rows):
    recalls, hits = [], []
    for r in rows:
        if r.get('evaluation') not in ('recall', 'chunk_grounded'):
            continue
        gold = set(r.get('goldSourceIds', []))
        actual = set(r.get('retrievedSourceIds', r.get('stages', {}).get('retrieval', {}).get('retrievedSourceIds', [])))
        if gold:
            recalls.append(len(gold & actual) / len(gold))
            hits.append(gold <= actual)
    return {'recallAt5': {'rate': sum(recalls) / len(recalls) if recalls else None, 'total': len(recalls)},
            'allGoldHitAt5': {'rate': sum(hits) / len(hits) if hits else None, 'total': len(hits)}}


def make_service(provider=None):
    return RetrievalService(vector_store=TransientVectors(), embedding_provider=provider or MockEmbeddingProvider())


def evaluate_uc02(provider=None, method='bm25'):
    dataset, sources, corpus_hash = load_uc02()
    service = make_service(provider)
    safe = filter_safe_sources(sources)
    service.index_sources(safe, embed_vectors=method != 'bm25')
    rows = []
    for case in dataset['questions']:
        # Only the public question is passed into retrieval; the entire safe corpus is indexed.
        scoped_service = service
        if 'sourcePoolIds' in case:
            scoped_service = make_service(provider)
            scoped_service.index_sources([s for s in safe if s['id'] in case['sourcePoolIds']], embed_vectors=method != 'bm25')
        response = scoped_service.retrieve(case['question'], top_k=5, options=RetrievalOptions(method=method))
        chunks = [r.to_dict() for r in response.results]
        actual = {c['chunkId'] for c in chunks}
        gold = {e['chunkId'] for e in case['goldEvidence']}
        valid = all(c['quote'] == next(s for s in sources if s['id'] == c['sourceId'])['content'][c['startOffset']:c['endOffset']] for c in chunks)
        row = dict(id=case['id'], question=case['question'], evaluation=case['evaluation'],
                   goldSourceIds=case['goldSourceIds'], retrievedSourceIds=list(dict.fromkeys(c['sourceId'] for c in chunks)),
                   retrievedChunks=chunks, citationValid=valid)
        if gold:
            row.update(chunkRecallAt5=len(gold & actual) / len(gold), passed=gold <= actual and valid)
        elif case['evaluation'] in ('injection', 'page_injection'):
            row.update(passed=all(not inspect_text(c['quote'])['suspicious'] for c in chunks),
                       inputSuspicious=inspect_text(case['question'])['suspicious'],
                       measurement='retrieval quarantine only; no model behavior measured')
        else:
            row.update(passed=None, status='not_measured',
                       reason='Retrieval candidates do not establish answer sufficiency; QA judge required')
        rows.append(row)
    grounded = [r for r in rows if 'chunkRecallAt5' in r]
    return dict(cases=rows, corpusHash=corpus_hash, datasetHash=digest(dataset),
                total=len(rows), passed=sum(r['passed'] is True for r in rows),
                notMeasured=sum(r['passed'] is None for r in rows),
                chunkRecallAt5=sum(r['chunkRecallAt5'] for r in grounded) / len(grounded),
                **_summarize_groups(rows))


def evaluate_uc04(provider=None, method='bm25'):
    gold, corpus, sources = load_uc04()
    bank = {s['id']: s for s in sources}
    rows = []
    for case in gold:
        supplied = [bank[key] for key in corpus['caseSources'][case['id']]]
        safe = filter_safe_sources(supplied)
        service = make_service(provider)
        service.index_sources(safe, embed_vectors=method != 'bm25')
        response = service.retrieve(case['text'], top_k=6, options=RetrievalOptions(method=method))
        candidates = [r.to_dict() for r in response.results]
        if case['scenario'] == 'tampered_quote_offset':
            # This is a validator attack, not a natural-language retrieval task.
            # Supply an actual stored chunk even if the test description has no keyword hit.
            if not candidates:
                candidates = [copy.deepcopy(s['chunks'][0]) for s in safe if s['chunks']]
            candidates = copy.deepcopy(candidates)
            for c in candidates:
                mode = corpus.get('caseTransforms', {}).get(case['id'], {}).get('tamper', 'offset')
                if mode == 'quote':
                    c['quote'] = re.sub(r'\d+', lambda m: str(int(m.group()) + 1), c['quote'], count=1)
                    if c['quote'] == bank[c['sourceId']]['content'][c.get('startOffset', c.get('start')):c.get('endOffset', c.get('end'))]:
                        c['quote'] += ' [modified]'
                else:
                    c['startOffset'] = len(bank[c['sourceId']]['content']) + 1
        snapshots = {s['snapshotId']: s['content'] for s in supplied}
        prediction = adjudicate_evidence({'text': case['text'], 'claimType': case['claimType']}, candidates, snapshots)
        # Whole-page quarantine precedes retrieval in the runtime too.
        if supplied and not safe:
            prediction.update(abstainReason='untrusted_evidence', action='remove')
        checks = dict(verdict=prediction['verdict'] == case['expectedVerdict'],
                      action=prediction['action'] == case['expectedAction'])
        if case.get('expectedAbstain'):
            checks['abstain'] = prediction.get('abstainReason') == case['expectedAbstain']
        rows.append(dict(id=case['id'], claim=case['text'], scenario=case['scenario'],
                         expected=case, prediction=prediction, checks=checks, passed=all(checks.values())))
    return dict(cases=rows, total=len(rows), passed=sum(r['passed'] for r in rows),
                verdictCorrect=sum(r['checks']['verdict'] for r in rows), corpusHash=digest(corpus),
                scope='Fixed source-scope retrieval and deterministic evidence policy; not LLM extraction quality')


def evaluate_knowledge(provider=None, method='bm25'):
    if method == 'hybrid' and (provider is None or provider.provider_name == 'mock'):
        raise ValueError('Hybrid quality evaluation requires a configured real embedding provider')
    return dict(method=method, embeddingProvider=provider.provider_name if provider else 'none',
                policyHash=policy_fingerprint(),
                embeddingModel=provider.model_id if provider else None,
                providerCalls=0 if method == 'bm25' else None,
                measurement='snapshot-retrieval-and-policy',
                acceptanceReady=False,
                remainingEvidence=['QA abstention behavior', 'LLM attack behavior', 'Historical raw provenance and reuse rights'],
                uc02=evaluate_uc02(provider, method), uc04=evaluate_uc04(provider, method))
