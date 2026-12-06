"""Private lexical candidate index. No DB constructor, DDL or embedding writes.

The checker can also receive an already prepared tenant read retriever. This
fallback indexes only in process memory and never creates a global vector DB.
"""
from .retrieval.service import RetrievalService
from .retrieval.provider import MockEmbeddingProvider


class ReadOnlyVectors:
    def search(self, **kwargs):
        return []

    def get_embeddings(self, *args):
        return {}

    def save_embeddings(self, *args, **kwargs):
        raise PermissionError('Checker cannot write embeddings.')


class TransientVectors:
    """Request-local embedding cache; no database or source writes."""
    transient = True

    def __init__(self):
        self.vectors = {}

    def get_embeddings(self, model_id, chunk_ids):
        bank = self.vectors.get(model_id, {})
        return {key: bank[key] for key in chunk_ids if key in bank}

    def save_embeddings(self, model_id, items):
        bank = self.vectors.setdefault(model_id, {})
        items = list(items)
        bank.update(items)
        return len(items)

    def search(self, model_id, query_vector, top_k=20, candidate_chunk_ids=None):
        import numpy as np
        query = np.asarray(query_vector, dtype=float)
        query = query / (np.linalg.norm(query) or 1)
        ranked = []
        for key, values in self.vectors.get(model_id, {}).items():
            if candidate_chunk_ids is not None and key not in candidate_chunk_ids:
                continue
            vector = np.asarray(values, dtype=float)
            score = float(np.dot(query, vector / (np.linalg.norm(vector) or 1)))
            ranked.append((key, score))
        ranked.sort(key=lambda item: (-item[1], item[0]))
        return [(key, score, i + 1) for i, (key, score) in enumerate(ranked[:top_k])]


def checker_retriever():
    from .retrieval.provider import EmbeddingProviderFactory
    provider = EmbeddingProviderFactory.create()
    service = RetrievalService(vector_store=TransientVectors(), embedding_provider=provider)
    service.checker_method = 'bm25' if provider.provider_name == 'mock' else 'hybrid'
    return service
