"""Application adapter: real hybrid retrieval when embeddings are configured."""
from .source_retrieval import retrieve as keyword_retrieve, snapshot
from .retrieval import RetrievalService, RetrievalOptions
from .retrieval.provider import EmbeddingProviderFactory
import re
from itertools import zip_longest


def research_subqueries(query):
    """Split explicit multipart questions without consulting evaluation labels."""
    parts = [part.strip() for part in re.split(r'(?<=[?？])\s+', query) if part.strip()]
    return parts[:5] if len(parts) > 1 else []


def retrieve(sources, query, brand=None, top_k=16, max_sources=4, *, provider=None,
             db_path=None, use_embeddings=True):
    security_trace = [{'chunkId': c['id'], 'reasons': c['security']['reasons']}
                      for source in sources for c in snapshot(source)['chunks']
                      if c['security']['suspicious']]
    if not use_embeddings:
        result = keyword_retrieve(sources, query, brand=brand, top_k=top_k, max_sources=max_sources)
        result['embeddingStatus'] = 'unconfigured; keyword-only fallback'
        result['securityTrace'] = security_trace
        return result
    provider = provider or EmbeddingProviderFactory.create()
    if provider.provider_name == 'mock':
        result = keyword_retrieve(sources, query, brand=brand, top_k=top_k, max_sources=max_sources)
        result['embeddingStatus'] = 'unconfigured; keyword-only fallback'
        result['securityTrace'] = security_trace
        return result
    transient_vectors = False
    try:
        try:
            service = RetrievalService(embedding_provider=provider, db_path_or_store=db_path)
        except Exception as error:
            # PostgreSQL without pgvector can still run genuine dense retrieval
            # in an isolated transient index. Do not discard working embeddings.
            if getattr(error, 'sqlstate', None) != '0A000':
                raise
            service = RetrievalService(embedding_provider=provider)
            transient_vectors = True
        response = service.retrieve(query, sources=sources, top_k=top_k,
                                    options=RetrievalOptions(max_sources=max_sources))
        subqueries = research_subqueries(query)
        if subqueries:
            # Reuse the already indexed corpus. Reserve evidence for each question
            # before filling remaining slots by the original hybrid ranking.
            responses = [service.retrieve(part, top_k=max(top_k * 2, 10),
                         options=RetrievalOptions(max_sources=max_sources)) for part in subqueries]
            selected, seen, source_ids = [], set(), set()
            pools = []
            for part_response in responses:
                ranked = part_response.results
                dense = [item for item in ranked if item.scores.get('vectorSimilarity') is not None]
                # Lexical overlap can crowd out complementary cross-language evidence.
                # Reserve both channels per question, within the same final evidence cap.
                best_dense = max(dense, key=lambda item: item.scores['vectorSimilarity'], default=None)
                pools.append(ranked[:1] + ([best_dense] if best_dense is not None else []) + ranked[1:])
            candidates = [item for group in zip_longest(*pools) for item in group if item is not None]
            candidates += response.results
            for item in candidates:
                if item.chunk_id in seen or (item.source_id not in source_ids and len(source_ids) >= max_sources):
                    continue
                selected.append(item)
                seen.add(item.chunk_id)
                source_ids.add(item.source_id)
                if len(selected) == top_k:
                    break
            response.results = selected
            for rank, item in enumerate(selected, 1):
                item.rank = rank
            response.abstained = not selected
            response.abstain_reason = None if selected else response.abstain_reason
            response.sources = [{**source, 'chunks': [item.to_dict() for item in selected if item.source_id == source['id']]}
                                for source in sources if source['id'] in source_ids]
            response.stats['subqueries'] = subqueries
            response.stats['subquerySelection'] = 'round-robin hybrid and dense candidates'
            response.stats['candidateTrace'] = [row for r in [response, *responses]
                for row in r.stats.get('candidateTrace', [])]
            for row in response.stats['candidateTrace']:
                row['selected'] = row['chunkId'] in seen
                row['reason'] = 'selected' if row['selected'] else 'rank_or_source_limit'
        result = response.to_dict()
    except Exception as exc:
        result = keyword_retrieve(sources, query, brand=brand, top_k=top_k, max_sources=max_sources)
        result['embeddingStatus'] = f'{provider.provider_name} unavailable; keyword-only fallback'
        result['securityTrace'] = security_trace
        return result
    # Preserve canonical chunk fields required by Writer and citation validators.
    bank = {s['id']: snapshot(s) for s in sources}
    projected = []
    for source in result['sources']:
        original = bank[source['id']]
        selected = {c['chunkId']: c for c in source['chunks']}
        chunks = [{**c, 'scores': selected[c['id']]['scores'], 'score': selected[c['id']]['score']}
                  for c in original['chunks'] if c['id'] in selected]
        projected.append({**original, 'chunks': chunks,
                          'selectedText': '\n'.join(c['quote'] for c in chunks)})
    result['sources'] = projected
    result['chunks'] = [c for s in projected for c in s['chunks']]
    result['embeddingStatus'] = provider.provider_name
    if transient_vectors:
        result['vectorStorage'] = 'transient; pgvector unavailable'
    result['securityTrace'] = security_trace
    return result
