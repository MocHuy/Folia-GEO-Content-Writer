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


def configured_client(config, transport=None):
    resolved = resolve_llm_config(config)
    if not resolved:
        return None
    return Client.from_resolved(resolved, transport=transport)
