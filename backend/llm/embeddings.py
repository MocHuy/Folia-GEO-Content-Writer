"""Upstage query embeddings; bounded batches, no retries or fixture fallback."""
import math
import httpx

from backend.domains.brand.semantic_dedup import DedupError, unit_vectors

ENDPOINT = 'https://api.upstage.ai/v1/embeddings'
MODEL = 'solar-embedding-2-query'
MAX_TEXTS = 120


class UpstageEmbeddings:
    origin = 'provider'

    def __init__(self, key, *, timeout=60, transport=None):
        if not isinstance(key, str) or not key.strip():
            raise DedupError('embedding_unconfigured')
        if not math.isfinite(timeout) or timeout <= 0:
            raise DedupError('invalid_timeout')
        self.model = dict(provider='upstage', name=MODEL, revision=None)
        self.requests = []
        self.last_vectors = None
        self.client = httpx.Client(headers={'Authorization': f'Bearer {key}'},
                                   timeout=timeout, transport=transport, follow_redirects=False)

    def close(self):
        self.client.close()

    def embed(self, texts):
        self.last_vectors = None
        if (not isinstance(texts, list) or not 1 <= len(texts) <= MAX_TEXTS
                or any(not isinstance(t, str) or not t.strip() for t in texts)):
            raise DedupError('invalid_embedding_input')
        vectors, dimension, usages = [], None, []
        for start in range(0, len(texts), 100):
            batch = texts[start:start + 100]
            record = dict(request=len(self.requests) + 1, input_count=len(batch),
                          requested_model=MODEL, response_model=None, revision=None,
                          http_status=None, usage=None, error=None)
            self.requests.append(record)
            try:
                response = self.client.post(ENDPOINT, json={'model': MODEL, 'input': batch})
                record['http_status'] = response.status_code
                if response.status_code != 200:
                    raise DedupError('embedding_http_error')
                try:
                    body = response.json()
                except (ValueError, RecursionError):
                    raise DedupError('embedding_invalid_json') from None
                if not isinstance(body, dict) or body.get('model') != MODEL:
                    # Never copy arbitrary upstream strings into diagnostics.
                    record['response_model_status'] = 'missing_or_mismatch'
                    raise DedupError('embedding_model_mismatch')
                record['response_model'] = MODEL
                data = body.get('data')
                if not isinstance(data, list) or len(data) != len(batch):
                    raise DedupError('embedding_count_mismatch')
                ordered = {}
                for item in data:
                    if (not isinstance(item, dict) or type(item.get('index')) is not int
                            or not 0 <= item['index'] < len(batch) or item['index'] in ordered):
                        raise DedupError('embedding_invalid_indices')
                    ordered[item['index']] = item.get('embedding')
                raw = [ordered[i] for i in range(len(batch))]
                _, dimension = unit_vectors(raw, len(batch), dimension)
                vectors.extend(raw)
                usage = body.get('usage')
                record['usage'] = {k: usage[k] for k in ('prompt_tokens', 'total_tokens')
                                   if type(usage.get(k)) is int and usage[k] >= 0} if isinstance(usage, dict) else None
                usages.append(record['usage'])
            except httpx.TimeoutException as error:
                code = next((code for cls, code in ((httpx.ConnectTimeout, 'timeout_connect'),
                    (httpx.ReadTimeout, 'timeout_read'), (httpx.WriteTimeout, 'timeout_write'),
                    (httpx.PoolTimeout, 'timeout_pool')) if isinstance(error, cls)), 'timeout')
                record['error'] = code
                raise DedupError(code) from None
            except DedupError as error:
                record['error'] = error.issue['code']
                raise
            except Exception:
                record['error'] = 'embedding_transport_failed'
                raise DedupError('embedding_transport_failed') from None
        self.last_vectors = vectors
        return dict(vectors=vectors, model=self.model.copy(), usage={'batches': usages})
