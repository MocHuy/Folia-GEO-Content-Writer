"""Application adapter: real hybrid retrieval when embeddings are configured."""
from .source_retrieval import retrieve as keyword_retrieve, snapshot
from .retrieval import RetrievalService, RetrievalOptions
from .retrieval.provider import EmbeddingProviderFactory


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
