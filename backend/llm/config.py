"""LLM Provider and Model Registry configuration."""
from collections.abc import Mapping
from dataclasses import dataclass
import json
import math
from typing import Optional
from urllib.parse import urlparse

@dataclass(frozen=True)
class ModelSpec:
    name: str
    provider: str
    base_url: str
    max_tokens: int = 32768
    supports_thinking: bool = False
    enable_thinking: bool = False
    response_format_type: str = "json_object"  # "json_schema" | "json_object" | "prompting"
    timeout: float = 120.0
    description: str = ""


DEFAULT_MAX_TOKENS = 32768

UPSTAGE_MODEL_LIMITS = {
    "solar-mini4": 131072,
    "solar-pro4": 131072,
    "solar-1-mini-chat": 4096,
}
UPSTAGE_DEFAULT_OUTPUT_LIMIT = 4096
UPSTAGE_MAX_ALLOWED_OUTPUT_TOKENS = 131072


def resolve_upstage_model_max_tokens(model_name: str, config: Mapping) -> int:
    """Resolve validated max output tokens for an Upstage model.

    Official limits:
      - solar-mini4: 131,072 max output tokens (512K context)
      - solar-pro4: 131,072 max output tokens (512K context)
      - solar-1-mini-chat: 4,096 max output tokens
      - default fallback: 4,096 max output tokens

    Configured overrides via UPSTAGE_<MODEL>_MAX_TOKENS or UPSTAGE_MAX_TOKENS
    are validated and clamped to the official ceiling.
    """
    matched_limit = UPSTAGE_DEFAULT_OUTPUT_LIMIT
    for prefix, limit in UPSTAGE_MODEL_LIMITS.items():
        if model_name == prefix or model_name.startswith(prefix + "-"):
            matched_limit = limit
            break

    m_key = model_name.upper().replace("-", "_").replace(".", "_")
    configured_val = config.get(f"UPSTAGE_{m_key}_MAX_TOKENS") or config.get("UPSTAGE_MAX_TOKENS")

    if configured_val is not None and str(configured_val).strip():
        try:
            val = int(str(configured_val).strip())
            if val > 0:
                return min(val, matched_limit)
        except (ValueError, TypeError):
            pass

    return matched_limit


def is_valid_http_url(url: str) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        u = urlparse(url.strip())
        return (
            u.scheme in {"http", "https"}
            and bool(u.hostname)
            and u.port != 0
            and u.username is None
            and u.password is None
            and not (u.query or u.fragment)
        )
    except Exception:
        return False


def split_secret_keys(*values) -> list[str]:
    """Parse one or more env values (comma/newline/space-separated) into deduplicated secret keys."""
    keys: list[str] = []
    for raw in values:
        if raw is None:
            continue
        items = raw if isinstance(raw, (list, tuple)) else [raw]
        for item in items:
            if not isinstance(item, str):
                continue
            for token in item.replace("\r", "\n").replace("\n", ",").split(","):
                cleaned = token.strip().strip("'\"")
                if not cleaned or cleaned.startswith("your_") or cleaned.startswith("replace_with_"):
                    continue
                if cleaned not in keys:
                    keys.append(cleaned)
    return keys


def _setting(config: Mapping, name: str) -> str:
    value = str(config.get(name) or "").strip()
    return "" if value.startswith("your_") or value.startswith("replace_with_") else value


def _is_official_upstage_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.netloc.lower() in {
        "api.upstage.ai", "api.upstage.ai:443",
    }


def resolve_llm_config(config: Mapping) -> Optional[dict]:
    """Resolve chat settings, keeping the Upstage key on its official HTTPS origin."""
    if not isinstance(config, Mapping):
        return None

    default_model = _setting(config, "MODEL")
    base_url = _setting(config, "BASE_URL").rstrip("/")
    if not default_model or not is_valid_http_url(base_url):
        return None

    provider = _setting(config, "LLM_PROVIDER").lower()
    if not provider:
        provider = "upstage" if urlparse(base_url).hostname == "api.upstage.ai" else "generic"
    if provider not in {"generic", "openai", "uit", "upstage"}:
        return None
    provider_label = {"uit": "uit", "upstage": "Upstage"}.get(provider, "LLM")

    models = list(dict.fromkeys([default_model] + [
        model.strip() for model in _setting(config, "MODELS").split(",") if model.strip()
    ]))
    if any(model.startswith("your_") or len(model) > 128 for model in models):
        return None

    try:
        model_urls = json.loads(_setting(config, "MODEL_BASE_URLS") or "{}")
    except (ValueError, TypeError):
        return None
    if not isinstance(model_urls, dict) or any(
        not isinstance(model, str) or not model.strip() or not is_valid_http_url(url)
        for model, url in model_urls.items()
    ):
        return None

    endpoints = {model: model_urls.get(model, base_url).strip().rstrip("/") for model in models}
    api_keys = split_secret_keys(_setting(config, "API_KEY"))
    key = api_keys[0] if api_keys else ""
    extra_keys = api_keys[1:] if len(api_keys) > 1 else []
    upstage_keys = (
        split_secret_keys(
            _setting(config, "UPSTAGE_API_KEY"),
            _setting(config, "UPSTAGE_API_KEY_FALLBACK"),
            _setting(config, "UPSTAGE_API_KEYS"),
        )
        if provider == "upstage"
        else []
    )
    if upstage_keys and _is_official_upstage_url(base_url) and all(
        _is_official_upstage_url(url) for url in endpoints.values()
    ):
        key = upstage_keys[0]
        extra_keys = upstage_keys[1:]
    if not key:
        return None

    try:
        timeout = float(_setting(config, "TIMEOUT") or 120.0)
        if not math.isfinite(timeout) or timeout <= 0:
            timeout = 120.0
    except (ValueError, TypeError):
        timeout = 120.0

    response_format = _setting(config, "RESPONSE_FORMAT").lower()
    if not response_format:
        response_format = "json_object" if provider == "uit" else "json_schema"
    if response_format not in {"json_object", "json_schema", "prompting"}:
        return None
    thinking = _setting(config, "ENABLE_THINKING").lower() in {"true", "1", "yes"}

    specs = {}
    for model in models:
        supports_thinking = provider == "uit" and "qwen" in model.lower()
        specs[model] = ModelSpec(
            name=model,
            provider=provider_label,
            base_url=endpoints[model],
            max_tokens=(
                resolve_upstage_model_max_tokens(model, config)
                if provider == "upstage" else DEFAULT_MAX_TOKENS
            ),
            supports_thinking=supports_thinking,
            enable_thinking=supports_thinking and thinking,
            response_format_type=response_format,
            timeout=timeout,
        )

    return {
        "key": key,
        "extra_keys": extra_keys,
        "default_model": default_model,
        "base_url": specs[default_model].base_url,
        "provider": provider_label,
        "models": models,
        "specs": specs,
        "timeout": timeout,
    }
