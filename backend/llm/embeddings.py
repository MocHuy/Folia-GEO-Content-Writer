"""Upstage query embeddings; bounded batches with multi-key failover, no fixture fallback."""
import math
import threading
import time
import httpx

from backend.domains.brand.semantic_dedup import DedupError, unit_vectors
from backend.llm.config import split_secret_keys

ENDPOINT = 'https://api.upstage.ai/v1/embeddings'
MODEL = 'solar-embedding-2-query'
MAX_TEXTS = 120


class UpstageEmbeddings:
    origin = 'provider'

    def __init__(self, key, *, timeout=60, transport=None, fallback_keys=None):
        self.keys = split_secret_keys(key, fallback_keys)
        if not self.keys:
            raise DedupError('embedding_unconfigured')
        if not math.isfinite(timeout) or timeout <= 0:
            raise DedupError('invalid_timeout')
        self.key = self.keys[0]
        self.model = dict(provider='upstage', name=MODEL, revision=None)
        self.requests = []
        self.last_vectors = None
        self._key_cooldowns = {}
        self._cooldown_lock = threading.Lock()
        self.client = httpx.Client(timeout=timeout, transport=transport, follow_redirects=False)

    def _ordered_keys(self):
        now_mono = time.monotonic()
        with self._cooldown_lock:
            active = [k for k in self.keys if self._key_cooldowns.get(k, 0) <= now_mono]
        return active or [self.keys[0]]

    def _mark_cooldown(self, api_key, status=None):
        if len(self.keys) <= 1:
            return
        ttl = 300 if status in (401, 402, 403) else 60
        with self._cooldown_lock:
            self._key_cooldowns[api_key] = time.monotonic() + ttl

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
            keys = self._ordered_keys()
            batch_done = False
            for key_index, active_key in enumerate(keys):
                has_next = key_index + 1 < len(keys)
                record = dict(request=len(self.requests) + 1, input_count=len(batch),
                              requested_model=MODEL, response_model=None, revision=None,
                              http_status=None, usage=None, error=None)
                self.requests.append(record)
                try:
                    response = self.client.post(
                        ENDPOINT,
                        headers={'Authorization': f'Bearer {active_key}'},
                        json={'model': MODEL, 'input': batch},
                    )
                    record['http_status'] = response.status_code
                    if response.status_code != 200:
                        if has_next and response.status_code in (401, 402, 403, 429, 502, 503, 504):
                            self._mark_cooldown(active_key, response.status_code)
                            record['error'] = 'embedding_http_error'
                            continue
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
                    batch_done = True
                    break
                except httpx.TimeoutException as error:
                    code = next((code for cls, code in ((httpx.ConnectTimeout, 'timeout_connect'),
                        (httpx.ReadTimeout, 'timeout_read'), (httpx.WriteTimeout, 'timeout_write'),
                        (httpx.PoolTimeout, 'timeout_pool')) if isinstance(error, cls)), 'timeout')
                    record['error'] = code
                    if has_next:
                        self._mark_cooldown(active_key)
                        continue
                    raise DedupError(code) from None
                except DedupError as error:
                    record['error'] = error.issue['code']
                    raise
                except Exception:
                    record['error'] = 'embedding_transport_failed'
                    if has_next:
                        self._mark_cooldown(active_key)
                        continue
                    raise DedupError('embedding_transport_failed') from None
            if not batch_done:
                raise DedupError('embedding_http_error')
        self.last_vectors = vectors
        return dict(vectors=vectors, model=self.model.copy(), usage={'batches': usages})
