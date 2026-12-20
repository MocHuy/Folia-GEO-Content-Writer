"""Multipart retrieval keeps complementary dense evidence within the original cap."""
from types import SimpleNamespace

import pytest

from backend.domains.knowledge import hybrid
from backend.domains.knowledge.retrieval.schemas import RetrievalResponse, RetrievalResultItem


@pytest.mark.parametrize('max_sources,expected', [(3, {'first', 'second'}), (1, {'first'})])
def test_multipart_keeps_dense_evidence_beyond_shallow_lexical_results(monkeypatch, max_sources, expected):
    sources = [dict(id=key, title=key, content='\n'.join(f'{key} detail {i}.' for i in range(9)),
                    origin='self-authored-fixture', originalUrl=None)
               for key in ('first', 'second', 'overlap')]
    bank = {source['id']: hybrid.snapshot(source) for source in sources}

    def item(sid, index, similarity):
        c = bank[sid]['chunks'][index]
        return RetrievalResultItem(rank=index + 1, score=0.03, chunk_id=c['id'], source_id=sid,
            snapshot_id=c['snapshotId'], original_url=None, quote=c['quote'],
            start_offset=c['start'], end_offset=c['end'], heading_path=[], para_index=0,
            trust_tier=None, domain='local', metadata=c.get('metadata', {}), security=c['security'],
            scores={'vectorSimilarity': similarity})

    first = [item('first', i, 0.9 - i / 100) for i in range(8)]
    # Lexical matches in one language hide an independently relevant dense match.
    second = [item('overlap', i, 0.3) for i in range(6)] + [item('second', 0, 0.95)]
    calls = []

    class Service:
        def __init__(self, **kwargs):
            pass

        def retrieve(self, query, sources=None, top_k=5, options=None):
            calls.append((query, sources is not None))
            ranked = second if query == 'Second question?' else first
            return RetrievalResponse(query=query, method='hybrid-rrf', total_candidates=27,
                excluded_chunks=0, results=ranked[:top_k], sources=[], stats={'candidateTrace': []})

    monkeypatch.setattr(hybrid, 'RetrievalService', Service)
    result = hybrid.retrieve(sources, 'First question? Second question?', top_k=5,
        max_sources=max_sources, provider=SimpleNamespace(provider_name='offline-stub'))
    selected = result['chunks']
    assert expected <= {chunk['sourceId'] for chunk in selected}
    assert len(selected) <= 5
    assert len({chunk['sourceId'] for chunk in selected}) <= max_sources
    assert len({chunk['id'] for chunk in selected}) == len(selected)
    assert calls == [('First question? Second question?', True),
                     ('First question?', False), ('Second question?', False)]
    assert result['embeddingStatus'] == 'offline-stub'
