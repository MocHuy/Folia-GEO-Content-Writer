"""LLM Provider and Model Registry configuration."""
from dataclasses import dataclass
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


def resolve_llm_config(config: dict) -> Optional[dict]:
    """Resolve LLM provider configuration from an environment-like dictionary.

    Supports:
      1. UIT LLM provider (LLM_PROVIDER=uit or UIT_LLM_API_KEY present)
      2. Upstage official provider (UPSTAGE_API_KEY present or base_url is api.upstage.ai)
      3. Generic OpenAI-compatible provider (API_KEY + BASE_URL)
    """
    if not isinstance(config, dict):
        return None

    provider_env = (config.get("LLM_PROVIDER") or "").strip().lower()
    uit_key = (config.get("UIT_LLM_API_KEY") or "").strip()
    upstage_key = (config.get("UPSTAGE_API_KEY") or "").strip()
    generic_key = (config.get("API_KEY") or "").strip()

    # 1. UIT Provider
    if provider_env == "uit" or (uit_key and provider_env != "upstage"):
        key = uit_key or generic_key
        if not key:
            return None

        gemma_url = (config.get("UIT_LLM_GEMMA_BASE_URL") or UIT_GEMMA_DEFAULT_URL).strip().rstrip("/")
        qwen_url = (config.get("UIT_LLM_QWEN_BASE_URL") or UIT_QWEN_DEFAULT_URL).strip().rstrip("/")

        qwen_thinking = str(config.get("UIT_LLM_QWEN_ENABLE_THINKING", "false")).strip().lower() in ("true", "1", "yes")

        timeout_val = config.get("UIT_LLM_TIMEOUT") or config.get("TIMEOUT") or 120.0
        try:
            timeout = float(timeout_val)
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

    # 2. Upstage or Generic OpenAI provider
    key = generic_key or upstage_key
    if not key:
        return None

    model = (config.get("MODEL") or config.get("UPSTAGE_MODEL") or "solar-mini4").strip()
    base_url = (config.get("BASE_URL") or config.get("UPSTAGE_BASE_URL") or "https://api.upstage.ai/v1").strip().rstrip("/")

    try:
        parsed = urlparse(base_url)
        is_upstage = parsed.hostname == "api.upstage.ai"
    except Exception:
        is_upstage = False

    provider = "Upstage" if is_upstage else "LLM"
    models = list(dict.fromkeys([model] + (["solar-mini4", "solar-pro4"] if provider == "Upstage" else [])))

    timeout_val = config.get("TIMEOUT") or 120.0
    try:
        timeout = float(timeout_val)
    except (ValueError, TypeError):
        timeout = 120.0

    specs = {
        m: ModelSpec(
            name=m,
            provider=provider,
            base_url=base_url,
            max_tokens=4096 if provider == "Upstage" else 32768,
            supports_thinking=False,
            enable_thinking=False,
            response_format_type="json_schema" if provider == "Upstage" else "json_schema",
            timeout=timeout,
        )
        for m in models
    }

    return {
        "key": key,
        "default_model": model,
        "base_url": base_url,
        "provider": provider,
        "models": models,
        "specs": specs,
        "timeout": timeout,
    }
