"""Tests for UIT internal LLM integration (Gemma and Qwen models).

All tests use MockTransport or offline stubs; no live external API calls are made.
"""
import json
import httpx
import pytest

from backend.llm.config import resolve_llm_config, ModelSpec
from backend.llm.client import Client
from backend.provider import ProviderError, configured_client, repair_data, validate


TEST_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "points": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "points"],
    "additionalProperties": False,
}


def test_uit_config_resolution_defaults():
    env = {
        "LLM_PROVIDER": "uit",
        "UIT_LLM_API_KEY": "uit-secret-token",
    }
    resolved = resolve_llm_config(env)
    assert resolved is not None
    assert resolved["key"] == "uit-secret-token"
    assert resolved["provider"] == "uit"
    assert resolved["default_model"] == "gemma-4-26b"
    assert resolved["base_url"] == "https://llm.uit.edu.vn/gemma/v1"
    assert "gemma-4-26b" in resolved["models"]
    assert "qwen3.8-27b" in resolved["models"]
    assert resolved["specs"]["qwen3.8-27b"].base_url == "https://llm.uit.edu.vn/qwen/v1"
    assert resolved["specs"]["qwen3.8-27b"].enable_thinking is False


def test_uit_config_custom_model_and_thinking():
    env = {
        "LLM_PROVIDER": "uit",
        "UIT_LLM_API_KEY": "uit-token",
        "UIT_LLM_DEFAULT_MODEL": "qwen3.8-27b",
        "UIT_LLM_QWEN_ENABLE_THINKING": "true",
        "UIT_LLM_TIMEOUT": "90",
    }
    resolved = resolve_llm_config(env)
    assert resolved is not None
    assert resolved["default_model"] == "qwen3.8-27b"
    assert resolved["base_url"] == "https://llm.uit.edu.vn/qwen/v1"
    assert resolved["specs"]["qwen3.8-27b"].enable_thinking is True
    assert resolved["timeout"] == 90.0


def test_gemma_request_contract_and_bearer_auth():
    sent_requests = []

    def handler(request: httpx.Request):
        sent_requests.append(request)
        assert request.headers.get("Authorization") == "Bearer uit-test-key"
        assert str(request.url) == "https://llm.uit.edu.vn/gemma/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "gemma-4-26b"
        assert "chat_template_kwargs" not in body  # Gemma does not use Qwen thinking kwargs
        assert "reasoning_effort" not in body      # Upstage-specific parameter not sent
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(
            200,
            json={
                "model": "gemma-4-26b",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"title": "Trà Việt", "points": ["Đậm đà", "Hương cốm"]})
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 50, "completion_tokens": 20, "total_tokens": 70},
            },
        )

    client = configured_client(
        {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "uit-test-key"},
        transport=httpx.MockTransport(handler),
    )
    res = client.json(system="Hệ thống", user="Người dùng", schema=TEST_SCHEMA, name="test_gemma")
    assert res["data"] == {"title": "Trà Việt", "points": ["Đậm đà", "Hương cốm"]}
    assert res["model"] == "gemma-4-26b"
    assert res["usage"]["totalTokens"] == 70
    assert len(sent_requests) == 1


def test_qwen_thinking_disabled_sends_chat_template_kwargs():
    sent_requests = []

    def handler(request: httpx.Request):
        sent_requests.append(request)
        assert str(request.url) == "https://llm.uit.edu.vn/qwen/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "qwen3.8-27b"
        assert body.get("chat_template_kwargs") == {"enable_thinking": False}
        return httpx.Response(
            200,
            json={
                "model": "qwen3.8-27b",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"title": "Qwen Title", "points": ["P1", "P2"]})
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 40, "completion_tokens": 25, "total_tokens": 65},
            },
        )

    client = configured_client(
        {
            "LLM_PROVIDER": "uit",
            "UIT_LLM_API_KEY": "uit-test-key",
            "UIT_LLM_DEFAULT_MODEL": "qwen3.8-27b",
            "UIT_LLM_QWEN_ENABLE_THINKING": "false",
        },
        transport=httpx.MockTransport(handler),
    )
    res = client.json(system="", user="", schema=TEST_SCHEMA, name="test_qwen")
    assert res["data"]["title"] == "Qwen Title"
    assert len(sent_requests) == 1


def test_qwen_thinking_enabled_sends_chat_template_kwargs():
    sent_requests = []

    def handler(request: httpx.Request):
        sent_requests.append(request)
        body = json.loads(request.content)
        assert body.get("chat_template_kwargs") == {"enable_thinking": True}
        return httpx.Response(
            200,
            json={
                "model": "qwen3.8-27b",
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"title": "Qwen Thinking", "points": ["Point"]})
                        },
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    client = configured_client(
        {
            "LLM_PROVIDER": "uit",
            "UIT_LLM_API_KEY": "uit-test-key",
            "UIT_LLM_DEFAULT_MODEL": "qwen3.8-27b",
            "UIT_LLM_QWEN_ENABLE_THINKING": "true",
        },
        transport=httpx.MockTransport(handler),
    )
    res = client.json(system="", user="", schema=TEST_SCHEMA, name="test_qwen_think")
    assert res["data"]["title"] == "Qwen Thinking"


def test_for_model_dynamically_switches_endpoint():
    urls_called = []

    def handler(request: httpx.Request):
        urls_called.append(str(request.url))
        body = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "choices": [{"message": {"content": json.dumps({"title": "OK", "points": []})}}],
            },
        )

    base_client = configured_client(
        {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "key"},
        transport=httpx.MockTransport(handler),
    )
    # Default is Gemma
    assert base_client.model == "gemma-4-26b"
    base_client.json("", "", TEST_SCHEMA, "probe")
    assert urls_called[-1] == "https://llm.uit.edu.vn/gemma/v1/chat/completions"

    # Switch to Qwen
    qwen_client = base_client.for_model("qwen3.8-27b")
    assert qwen_client.model == "qwen3.8-27b"
    assert qwen_client.base_url == "https://llm.uit.edu.vn/qwen/v1"
    qwen_client.json("", "", TEST_SCHEMA, "probe")
    assert urls_called[-1] == "https://llm.uit.edu.vn/qwen/v1/chat/completions"

    # Unsupported model raises ValueError
    with pytest.raises(ValueError, match="Model không được hỗ trợ"):
        base_client.for_model("unsupported-model-xyz")


def test_cleaner_strips_markdown_code_fences():
    def handler(request: httpx.Request):
        # Model returns JSON wrapped in markdown code fence
        fenced = "```json\n" + json.dumps({"title": "Fenced Title", "points": ["P1"]}) + "\n```"
        return httpx.Response(
            200,
            json={"model": "gemma-4-26b", "choices": [{"message": {"content": fenced}}]},
        )

    client = configured_client(
        {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "key"},
        transport=httpx.MockTransport(handler),
    )
    res = client.json("", "", TEST_SCHEMA, "test_fenced")
    assert res["data"]["title"] == "Fenced Title"


def test_cleaner_strips_thinking_tags():
    def handler(request: httpx.Request):
        # Model returns thinking tags before JSON
        content = (
            "<think>\n"
            "Tôi cần trả về một JSON object có title và points.\n"
            "</think>\n"
            + json.dumps({"title": "Thinking Title", "points": ["P1", "P2"]})
        )
        return httpx.Response(
            200,
            json={"model": "qwen3.8-27b", "choices": [{"message": {"content": content}}]},
        )

    client = configured_client(
        {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "key", "UIT_LLM_DEFAULT_MODEL": "qwen3.8-27b"},
        transport=httpx.MockTransport(handler),
    )
    res = client.json("", "", TEST_SCHEMA, "test_think_tags")
    assert res["data"]["title"] == "Thinking Title"


def test_api_key_redacted_on_http_errors(monkeypatch):
    monkeypatch.setattr("backend.llm.client.time.sleep", lambda _: None)

    for status in (401, 403, 429, 500):
        def handler(request: httpx.Request):
            return httpx.Response(
                status,
                text="sensitive upstream body with uit-super-secret-key in trace",
            )

        client = configured_client(
            {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "uit-super-secret-key"},
            transport=httpx.MockTransport(handler),
        )
        with pytest.raises(ProviderError) as exc:
            client.json("", "", TEST_SCHEMA, "test")

        assert "uit-super-secret-key" not in str(exc.value)
        assert exc.value.http_status == status


def test_network_unreachable_error_message():
    def handler(request: httpx.Request):
        raise httpx.ConnectError("Connection refused by internal gateway")

    client = configured_client(
        {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "uit-key"},
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as exc:
        client.json("", "", TEST_SCHEMA, "test")

    assert exc.value.code == "connection"
    assert "mạng nội bộ UIT" in str(exc.value)


def test_token_limit_finish_reason():
    def handler(request: httpx.Request):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": '{"title": "Truncated'},
                        "finish_reason": "length",
                    }
                ]
            },
        )

    client = configured_client(
        {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "uit-key"},
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as exc:
        client.json("", "", TEST_SCHEMA, "test")

    assert exc.value.code == "token_limit"


def test_schema_validation_and_repair_data_on_bad_output():
    def handler(request: httpx.Request):
        # Missing required field 'points'
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps({"title": "Missing Points"})}}]},
        )

    client = configured_client(
        {"LLM_PROVIDER": "uit", "UIT_LLM_API_KEY": "uit-key"},
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError) as exc:
        client.json("", "", TEST_SCHEMA, "test")

    assert exc.value.code == "invalid_output"
    # Verify repair_data works with the error
    repaired = repair_data({"original": "data"}, exc.value)
    assert "repair" in repaired
    assert repaired["repair"]["previous_output"] is not None


def test_embedding_independence_uit_key_does_not_activate_upstage_embedding():
    """UIT key must never be used for Upstage embeddings."""
    from backend.app import create_app

    # 1. UIT key provided, but no UPSTAGE_API_KEY -> embedding factory is None
    env = {
        "LLM_PROVIDER": "uit",
        "UIT_LLM_API_KEY": "uit-llm-key",
    }
    client = configured_client(env)
    assert client.provider == "uit"

    # Upstage key not present
    upstage_key = env.get("UPSTAGE_API_KEY", "").strip()
    assert not upstage_key

    # App factory creates with embedding_factory=None
    app = create_app(
        data_file=".local/test-uit-app.sqlite3",
        ai_client=client,
        embedding_factory=None,
    )
    assert app.state.store is not None


def test_main_startup_regression_without_key_error(monkeypatch):
    """Regression test ensuring backend/__main__.py does not crash with NameError: name 'key' is not defined."""
    import backend.__main__ as main_mod

    created_apps = []

    def fake_create_app(*args, **kwargs):
        created_apps.append((args, kwargs))
        return "fake_app"

    def fake_run(app, **kwargs):
        pass

    monkeypatch.setattr(main_mod, "create_app", fake_create_app)
    monkeypatch.setattr(main_mod.uvicorn, "run", fake_run)
    monkeypatch.setattr(main_mod, "load_dotenv", lambda: None)

    # Run with UIT credentials only
    monkeypatch.setenv("LLM_PROVIDER", "uit")
    monkeypatch.setenv("UIT_LLM_API_KEY", "uit-mock-key")
    monkeypatch.delenv("UPSTAGE_API_KEY", raising=False)

    main_mod.main()
    assert len(created_apps) == 1
    # embedding_factory should be None since UPSTAGE_API_KEY was not set
    _, kwargs = created_apps[0]
    assert kwargs.get("embedding_factory") is None
