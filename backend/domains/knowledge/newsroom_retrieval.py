"""Article retrieval adapter preserving the original default workspace flow."""

from backend.agent.retrieval import retrieve as legacy_retrieve
from backend.domains.newsroom.scope import DEFAULT_NEWSROOM, scoped_sources
from backend.domains.knowledge.retrieval.service import RetrievalService


def retrieve_for_article(article, sources, query, *, top_k=16, max_sources=4, brand=None):
    sources = scoped_sources(sources, article.get('newsroomId', DEFAULT_NEWSROOM))
    from backend.domains.knowledge.article_sources import sources_for_article
    sources = sources_for_article(article, {'sources': sources, 'brand': brand or {}})
    if article.get('newsroomId', DEFAULT_NEWSROOM) == DEFAULT_NEWSROOM:
        return legacy_retrieve(sources, query, brand=brand, top_k=top_k, max_sources=max_sources)
    # The caller has already limited sources to the article's newsroom.
    from backend.domains.knowledge.retrieval.schemas import RetrievalOptions
    service = RetrievalService()
    return service.retrieve(query, sources=sources, top_k=top_k,
                            options=RetrievalOptions(method='hybrid', max_sources=max_sources)).to_dict()
