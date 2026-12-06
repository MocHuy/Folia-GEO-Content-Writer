"""Provider failover with separate credentials and shared request budgets."""
import time

from .client import Client
from ..contracts.llm_contracts import ProviderError


def can_failover(error):
    return (error.code in {'connection', 'timeout_connect', 'timeout_read', 'timeout_write',
                           'timeout_pool', 'invalid_json', 'invalid_output', 'token_limit'}
            or error.code == 'provider_http' and (
                error.http_status in {301, 302, 307, 308, 401, 403, 404, 408, 429}
                or (error.http_status or 0) >= 500))


class FallbackClient(Client):
    def __init__(self, clients, cooldowns=None):
        self.clients = clients
        self.primary = clients[0]
        self.provider = self.primary.provider
        self.cooldowns = cooldowns if cooldowns is not None else {}

    def __getattr__(self, name):
        return getattr(self.primary, name)

    def for_model(self, model):
        return FallbackClient([self.primary.for_model(model), *self.clients[1:]], self.cooldowns)

    def with_budget(self, reserve):
        return FallbackClient([c.with_budget(reserve) for c in self.clients], self.cooldowns)

    def json(self, *args, **kwargs):
        failures, request_count = [], 0
        last_error = None
        for client in self.clients:
            identity = (client.provider, client.base_url, client.model)
            if self.cooldowns.get(identity, 0) > time.monotonic():
                continue
            def reserve():
                nonlocal request_count
                if client.before_request:
                    client.before_request()
                request_count += 1
            try:
                result = client.with_budget(reserve).json(*args, **kwargs)
            except ProviderError as error:
                if not can_failover(error):
                    error.provider_fallbacks = failures
                    error.request_count = request_count
                    raise
                last_error = error
                failures.append({'provider': client.provider, 'model': client.model,
                                 'code': error.code, 'httpStatus': error.http_status})
                self.cooldowns[identity] = time.monotonic() + 60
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
