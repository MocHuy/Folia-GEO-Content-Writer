import json
"""Provider adapter. Environment is provided explicitly by the application entry point."""
import time
import math
from copy import deepcopy
from itertools import islice
from urllib.parse import urlparse
import httpx
from jsonschema import Draft202012Validator
from .agent.retrieval import POLICY

from .contracts.llm_contracts import (
    DIAGNOSTIC_STATES,
    FIELD_STATES,
    HTTP_ERROR_CODES,
    HTTP_ERROR_PARAMS,
    HTTP_ERROR_TYPES,
    ProviderError,
    http_error_diagnostics,
    inspect_http_error,
    provider_request_schema,
    repair_data,
    safe_diagnostic_status,
    safe_error_identifiers,
    safe_schema_issues,
    validate,
)

from .llm.client import Client
from .llm.config import resolve_llm_config


def unit_price(config, model):
    """USD per million tokens, entered by hand from the provider's price page; None when not set."""
    try:
        price = {"model": model, "input": float(config["MODEL_PRICE_INPUT"]), "output": float(config["MODEL_PRICE_OUTPUT"]),
                 "source": str(config.get("MODEL_PRICE_SOURCE") or "").strip() or None}
    except (KeyError, TypeError, ValueError):
        return None
    return price if all(math.isfinite(price[key]) and price[key] >= 0 for key in ("input", "output")) else None


def configured_client(config, transport=None):
    client = build_client(config, transport)
    if client is not None:
        client.unit_price = unit_price(config, client.model)
    return client


def build_client(config, transport=None):
    resolved = resolve_llm_config(config)
    if not resolved:
        return None
    primary = Client.from_resolved(resolved, transport=transport)
    clients = [primary]
    for name, official_url in (('OPENAI', 'https://api.openai.com/v1'),
                               ('UPSTAGE', 'https://api.upstage.ai/v1')):
        key = str(config.get(name + '_API_KEY') or '').strip()
        model = str(config.get(name + '_MODEL') or '').strip()
        base_url = str(config.get(name + '_BASE_URL') or official_url).strip().rstrip('/')
        if not key or key.startswith('your_') or not model or model.startswith('your_'):
            continue
        # A provider-specific key must never inherit another provider's endpoint.
        if base_url != official_url or primary.base_url == base_url:
            continue
        fallback = resolve_llm_config({'LLM_PROVIDER': name.lower(), 'BASE_URL': base_url,
            'API_KEY': key, 'MODEL': model, 'TIMEOUT': config.get('TIMEOUT', 120)})
        if fallback:
            clients.append(Client.from_resolved(fallback, transport=transport))
    if len(clients) == 1:
        return primary
    from .llm.fallback import FallbackClient
    return FallbackClient(clients)
