"""Provider failover with separate credentials and shared request budgets."""
import hashlib
import time

from .client import Client
from ..contracts.llm_contracts import ProviderError

OUTPUT_ERRORS = {'invalid_json', 'invalid_output', 'invalid_response', 'token_limit'}


def _client_key_tag(client):
    key = str(getattr(client, 'key', '') or '')
    return hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]


def can_failover(error):
    return (error.code in {'connection', 'timeout_connect', 'timeout_read', 'timeout_write',
                           'timeout_pool', 'timeout', *OUTPUT_ERRORS}
            or error.code == 'provider_http' and (
                error.http_status in {301, 302, 307, 308}
                or (error.http_status or 0) >= 400))


class FallbackClient(Client):
    def __init__(self, clients, cooldowns=None):
        self.clients = clients
        self.primary = clients[0]
        self.provider = self.primary.provider
        self.cooldowns = cooldowns if cooldowns is not None else {}

    def __getattr__(self, name):
        return getattr(self.primary, name)

    def for_model(self, model):
        updated = [
            c.for_model(model) if model in getattr(c, 'models', ()) else c
            for c in self.clients
        ]
        return FallbackClient(updated, self.cooldowns)

    def with_budget(self, reserve):
        return FallbackClient([c.with_budget(reserve) for c in self.clients], self.cooldowns)

    def json(self, *args, **kwargs):
        if kwargs.get('name') == 'geo_verify_claims':
            # Evidence adjudication is explicitly assigned to Upstage. Keep its
            # own credentials and budget hook; never fall back to UIT here.
            selected = [c for c in self.clients if c.provider.lower() == 'upstage']
            if not selected:
                raise ProviderError('upstage_unconfigured', 'Đối chiếu bằng chứng cần cấu hình Upstage.')
            if len(selected) != len(self.clients):
                return FallbackClient(selected, self.cooldowns).json(*args, **kwargs)
        failures, request_count = [], 0
        last_error = None
        for index, client in enumerate(self.clients):
            identity = (client.provider, client.base_url, _client_key_tag(client))
            if self.cooldowns.get(identity, 0) > time.monotonic():
                continue
            def reserve():
                nonlocal request_count
                if client.before_request:
                    client.before_request()
                request_count += 1
            try:
                # The final provider has nowhere to fail over. Give malformed
                # responses one bounded retry, charging the shared budget.
                for output_attempt in range(2):
                    try:
                        result = client.with_budget(reserve).json(*args, **kwargs)
                        break
                    except ProviderError as error:
                        if (index == len(self.clients) - 1 and output_attempt == 0
                                and error.code in OUTPUT_ERRORS):
                            continue
                        raise
            except ProviderError as error:
                if not can_failover(error):
                    error.provider_fallbacks = failures
                    error.request_count = request_count
                    raise
                last_error = error
                failures.append({'provider': client.provider, 'model': client.model,
                                 'code': error.code, 'httpStatus': error.http_status})
                # Invalid content is request-specific. A cooldown here would
                # suppress the workflow's subsequent validation/repair calls.
                if error.code not in OUTPUT_ERRORS:
                    ttl = 300 if getattr(error, 'http_status', None) in {401, 402, 403} else 60
                    self.cooldowns[identity] = time.monotonic() + ttl
                continue
            result['provider'] = client.provider
            result['model'] = result.get('model') or client.model
            result.setdefault('usage', {})['requestCount'] = request_count
            result['providerFallbacks'] = failures
            return result
        if last_error:
            last_error.provider_fallbacks = failures[:-1]
            last_error.request_count = request_count
            raise last_error
        raise ProviderError('connection', 'Các dịch vụ AI đang tạm ngưng sau lỗi kết nối; hãy thử lại sau ít phút.')
