"""LLM Provider and Model Registry configuration."""
from collections.abc import Mapping
from dataclasses import dataclass
import math
from typing import Dict, List, Optional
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


UIT_GEMMA_DEFAULT_URL = "https://llm.uit.edu.vn/gemma/v1"
UIT_QWEN_DEFAULT_URL = "https://llm.uit.edu.vn/qwen/v1"
UIT_DEFAULT_MAX_TOKENS = 32768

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


def resolve_llm_config(config: Mapping) -> Optional[dict]:
    """Resolve LLM provider configuration from an environment-like mapping.

    Supports:
      1. UIT LLM provider (LLM_PROVIDER=uit or UIT_LLM_API_KEY present)
      2. Upstage official provider (LLM_PROVIDER=upstage or UPSTAGE_API_KEY present)
      3. Generic OpenAI-compatible provider (LLM_PROVIDER=generic/openai or API_KEY + BASE_URL)

    Strict credential isolation is enforced:
      - UIT will NEVER receive UPSTAGE_API_KEY.
      - Upstage will NEVER receive UIT_LLM_API_KEY.
    """
    if not isinstance(config, Mapping):
        return None

    provider_env = (config.get("LLM_PROVIDER") or "").strip().lower()
    uit_key = (config.get("UIT_LLM_API_KEY") or "").strip()
    upstage_key = (config.get("UPSTAGE_API_KEY") or "").strip()
    generic_key = (config.get("API_KEY") or "").strip()
    base_url_env = (config.get("BASE_URL") or "").strip()
    upstage_base_url_env = (config.get("UPSTAGE_BASE_URL") or "").strip()

    # Determine target provider
    if provider_env == "uit":
        target_provider = "uit"
    elif provider_env == "upstage":
        target_provider = "upstage"
    elif provider_env in ("openai", "generic"):
        target_provider = "generic"
    elif not provider_env:
        # Auto-detect without cross-provider leakage
        if uit_key and not upstage_key:
            target_provider = "uit"
        elif upstage_key and not uit_key:
            target_provider = "upstage"
        elif uit_key and upstage_key:
            if "uit.edu.vn" in base_url_env:
                target_provider = "uit"
            elif "upstage.ai" in base_url_env or "upstage.ai" in upstage_base_url_env:
                target_provider = "upstage"
            else:
                target_provider = "uit"  # Default when ambiguous and uit_key present
        elif generic_key:
            if "uit.edu.vn" in base_url_env:
                target_provider = "uit"
            elif "upstage.ai" in base_url_env or "upstage.ai" in upstage_base_url_env:
                target_provider = "upstage"
            elif is_valid_http_url(base_url_env):
                target_provider = "generic"
            else:
                target_provider = "upstage"
        else:
            return None
    else:
        # Unknown provider_env
        return None

    # 1. UIT Provider
    if target_provider == "uit":
        # Resolve key: never use UPSTAGE_API_KEY
        if uit_key:
            key = uit_key
        elif generic_key and not upstage_key and "upstage.ai" not in base_url_env and "upstage.ai" not in upstage_base_url_env:
            key = generic_key
        else:
            return None

        gemma_url = (config.get("UIT_LLM_GEMMA_BASE_URL") or UIT_GEMMA_DEFAULT_URL).strip().rstrip("/")
        qwen_url = (config.get("UIT_LLM_QWEN_BASE_URL") or UIT_QWEN_DEFAULT_URL).strip().rstrip("/")

        if not is_valid_http_url(gemma_url) or not is_valid_http_url(qwen_url):
            return None

        qwen_thinking = str(config.get("UIT_LLM_QWEN_ENABLE_THINKING", "false")).strip().lower() in ("true", "1", "yes")

        timeout_val = config.get("UIT_LLM_TIMEOUT") or config.get("TIMEOUT") or 120.0
        try:
            timeout = float(timeout_val)
            if not math.isfinite(timeout) or timeout <= 0:
                timeout = 120.0
        except (ValueError, TypeError):
            timeout = 120.0

        default_model = (config.get("UIT_LLM_DEFAULT_MODEL") or "gemma-4-26b").strip()
        response_format_type = (config.get("UIT_LLM_RESPONSE_FORMAT") or "json_object").strip().lower()
        if response_format_type not in ("json_object", "json_schema", "prompting"):
            response_format_type = "json_object"

        specs: Dict[str, ModelSpec] = {
            "gemma-4-26b": ModelSpec(
                name="gemma-4-26b",
                provider="uit",
                base_url=gemma_url,
                max_tokens=UIT_DEFAULT_MAX_TOKENS,
                supports_thinking=False,
                enable_thinking=False,
                response_format_type=response_format_type,
                timeout=timeout,
                description="UIT Gemma 4 (26B) - Tác vụ nhanh, trích xuất thông tin và tạo bài",
            ),
            "qwen3.8-27b": ModelSpec(
                name="qwen3.8-27b",
                provider="uit",
                base_url=qwen_url,
                max_tokens=UIT_DEFAULT_MAX_TOKENS,
                supports_thinking=True,
                enable_thinking=qwen_thinking,
                response_format_type=response_format_type,
                timeout=timeout,
                description="UIT Qwen 3.8 (27B) - Tác vụ suy luận nhiều bước, kiểm tra phản biện",
            ),
        }

        # Support registering additional custom models via UIT_LLM_MODELS
        custom_models_str = (config.get("UIT_LLM_MODELS") or "").strip()
        if custom_models_str:
            for m in [x.strip() for x in custom_models_str.split(",") if x.strip()]:
                if m not in specs:
                    m_key = m.upper().replace("-", "_").replace(".", "_")
                    m_url = (config.get(f"UIT_LLM_{m_key}_BASE_URL") or gemma_url).strip().rstrip("/")
                    if is_valid_http_url(m_url):
                        specs[m] = ModelSpec(
                            name=m,
                            provider="uit",
                            base_url=m_url,
                            max_tokens=UIT_DEFAULT_MAX_TOKENS,
                            supports_thinking=False,
                            enable_thinking=False,
                            response_format_type=response_format_type,
                            timeout=timeout,
                            description=f"UIT Custom Model {m}",
                        )

        if default_model not in specs:
            specs[default_model] = ModelSpec(
                name=default_model,
                provider="uit",
                base_url=gemma_url,
                max_tokens=UIT_DEFAULT_MAX_TOKENS,
                supports_thinking=False,
                enable_thinking=False,
                response_format_type=response_format_type,
                timeout=timeout,
                description=f"UIT Model {default_model}",
            )

        models = list(specs.keys())
        if default_model in models:
            models.remove(default_model)
            models.insert(0, default_model)

        return {
            "key": key,
            "default_model": default_model,
            "base_url": specs[default_model].base_url,
            "provider": "uit",
            "models": models,
            "specs": specs,
            "timeout": timeout,
        }

    # 2. Upstage Provider
    if target_provider == "upstage":
        # Resolve key: never use UIT_LLM_API_KEY
        if upstage_key:
            key = upstage_key
        elif generic_key and not uit_key:
            key = generic_key
        else:
            return None

        model = (config.get("MODEL") or config.get("UPSTAGE_MODEL") or "solar-mini4").strip()
        base_url = (upstage_base_url_env or base_url_env or "https://api.upstage.ai/v1").strip().rstrip("/")

        if not is_valid_http_url(base_url):
            return None

        timeout_val = config.get("TIMEOUT") or 120.0
        try:
            timeout = float(timeout_val)
            if not math.isfinite(timeout) or timeout <= 0:
                timeout = 120.0
        except (ValueError, TypeError):
            timeout = 120.0

        models = list(dict.fromkeys([model, "solar-mini4", "solar-pro4"]))
        specs = {
            m: ModelSpec(
                name=m,
                provider="Upstage",
                base_url=base_url,
                max_tokens=resolve_upstage_model_max_tokens(m, config),
                supports_thinking=False,
                enable_thinking=False,
                response_format_type="json_schema",
                timeout=timeout,
            )
            for m in models
        }

        return {
            "key": key,
            "default_model": model,
            "base_url": base_url,
            "provider": "Upstage",
            "models": models,
            "specs": specs,
            "timeout": timeout,
        }

    # 3. Generic OpenAI-compatible Provider
    if target_provider == "generic":
        key = generic_key
        if not key:
            return None

        model = (config.get("MODEL") or "default-model").strip()
        base_url = base_url_env.strip().rstrip("/")

        if not is_valid_http_url(base_url):
            return None

        timeout_val = config.get("TIMEOUT") or 120.0
        try:
            timeout = float(timeout_val)
            if not math.isfinite(timeout) or timeout <= 0:
                timeout = 120.0
        except (ValueError, TypeError):
            timeout = 120.0

        specs = {
            model: ModelSpec(
                name=model,
                provider="LLM",
                base_url=base_url,
                max_tokens=32768,
                supports_thinking=False,
                enable_thinking=False,
                response_format_type="json_schema",
                timeout=timeout,
            )
        }

        return {
            "key": key,
            "default_model": model,
            "base_url": base_url,
            "provider": "LLM",
            "models": [model],
            "specs": specs,
            "timeout": timeout,
        }

    return None
