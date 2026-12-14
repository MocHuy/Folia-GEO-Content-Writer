"""Tests for UIT internal LLM integration (Gemma and Qwen models).

All tests use MockTransport or offline stubs; no live external API calls are made.
"""
import json
import httpx
import pytest

from backend.llm.config import resolve_llm_config, ModelSpec
from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError, repair_data, validate
from backend.llm.provider import configured_client


TEST_BASE_URL = "http://testserver/v1"
TEST_ALT_BASE_URL = "http://testserver-alt/v1"

TEST_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "points": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "points"],
    "additionalProperties": False,
}


def uit_env(config):
    return {
        "MODEL": "gemma-test",
        "BASE_URL": TEST_BASE_URL,
        "MODEL_BASE_URLS": json.dumps({"qwen-test": TEST_ALT_BASE_URL}),
        "MODELS": "qwen-test",
        **config,
    }


@pytest.mark.parametrize('config', [
    {'LLM_PROVIDER': 'uit'},
    {'LLM_PROVIDER': 'uit', 'API_KEY': ''},
    {'LLM_PROVIDER': 'uit', 'API_KEY': 'stub-key'},
    {'LLM_PROVIDER': 'uit', 'API_KEY': 'your_api_key',
     'MODEL': 'your_model', 'BASE_URL': 'your_base_url'},
])
def test_uit_missing_configuration_does_not_create_a_client(config):
    assert resolve_llm_config(config) is None
    assert configured_client(config) is None


@pytest.mark.parametrize('model', ['gemma-test', 'qwen-test'])
def test_uit_single_model_requires_only_its_configured_endpoint(model):
    config = {'LLM_PROVIDER': 'uit', 'API_KEY': 'stub-key',
              'MODEL': model, 'BASE_URL': TEST_BASE_URL}
    resolved = resolve_llm_config(config)
    assert resolved['models'] == [model]
    assert resolved['base_url'] == config['BASE_URL']


def test_uit_uses_explicit_model_endpoints_and_shared_settings():
    config = uit_env({'LLM_PROVIDER': 'uit', 'API_KEY': 'stub-key',
                      'MODELS': 'extra-test',
                      'MODEL_BASE_URLS': json.dumps({'extra-test': TEST_ALT_BASE_URL})})
    resolved = resolve_llm_config(config)
    assert resolved['specs']['extra-test'].base_url == TEST_ALT_BASE_URL
    shared = resolve_llm_config({'LLM_PROVIDER': 'uit', 'API_KEY': 'stub-key',
                                'MODEL': 'custom-test', 'BASE_URL': TEST_BASE_URL})
    assert shared['default_model'] == 'custom-test'
    assert shared['base_url'] == TEST_BASE_URL


def test_uit_config_resolution_from_environment():
    env = uit_env({
        "LLM_PROVIDER": "uit",
        "API_KEY": "uit-secret-token",
    })
    resolved = resolve_llm_config(env)
    assert resolved is not None
    assert resolved["key"] == "uit-secret-token"
    assert resolved["provider"] == "uit"
    assert resolved["default_model"] == "gemma-test"
    assert resolved["base_url"] == TEST_BASE_URL
    assert "gemma-test" in resolved["models"]
    assert "qwen-test" in resolved["models"]
    assert resolved["specs"]["qwen-test"].base_url == TEST_ALT_BASE_URL
    assert resolved["specs"]["qwen-test"].enable_thinking is False


def test_uit_config_custom_model_and_thinking():
    env = uit_env({
        "LLM_PROVIDER": "uit",
        "API_KEY": "uit-token",
        "MODEL": "qwen-test",
        "ENABLE_THINKING": "true",
        "TIMEOUT": "90",
    })
    resolved = resolve_llm_config(env)
    assert resolved is not None
    assert resolved["default_model"] == "qwen-test"
    assert resolved["base_url"] == TEST_ALT_BASE_URL
    assert resolved["specs"]["qwen-test"].enable_thinking is True
    assert resolved["timeout"] == 90.0


def test_gemma_request_contract_and_bearer_auth():
    sent_requests = []

    def handler(request: httpx.Request):
        sent_requests.append(request)
        assert request.headers.get("Authorization") == "Bearer uit-test-key"
        assert str(request.url) == TEST_BASE_URL + "/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "gemma-test"
        assert "chat_template_kwargs" not in body  # Gemma does not use Qwen thinking kwargs
        assert "reasoning_effort" not in body      # Upstage-specific parameter not sent
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(
            200,
            json={
                "model": "gemma-test",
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
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-test-key"}),
        transport=httpx.MockTransport(handler),
    )
    res = client.json(system="Hệ thống", user="Người dùng", schema=TEST_SCHEMA, name="test_gemma")
    assert res["data"] == {"title": "Trà Việt", "points": ["Đậm đà", "Hương cốm"]}
    assert res["model"] == "gemma-test"
    assert res["usage"]["totalTokens"] == 70
    assert len(sent_requests) == 1


def test_qwen_thinking_disabled_sends_chat_template_kwargs():
    sent_requests = []

    def handler(request: httpx.Request):
        sent_requests.append(request)
        assert str(request.url) == TEST_ALT_BASE_URL + "/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "qwen-test"
        assert body.get("chat_template_kwargs") == {"enable_thinking": False}
        return httpx.Response(
            200,
            json={
                "model": "qwen-test",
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
        uit_env({
            "LLM_PROVIDER": "uit",
            "API_KEY": "uit-test-key",
            "MODEL": "qwen-test",
            "ENABLE_THINKING": "false",
        }),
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
                "model": "qwen-test",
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
        uit_env({
            "LLM_PROVIDER": "uit",
            "API_KEY": "uit-test-key",
            "MODEL": "qwen-test",
            "ENABLE_THINKING": "true",
        }),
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
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "key"}),
        transport=httpx.MockTransport(handler),
    )
    # Default is Gemma
    assert base_client.model == "gemma-test"
    base_client.json("", "", TEST_SCHEMA, "probe")
    assert urls_called[-1] == TEST_BASE_URL + "/chat/completions"

    # Switch to Qwen
    qwen_client = base_client.for_model("qwen-test")
    assert qwen_client.model == "qwen-test"
    assert qwen_client.base_url == TEST_ALT_BASE_URL
    qwen_client.json("", "", TEST_SCHEMA, "probe")
    assert urls_called[-1] == TEST_ALT_BASE_URL + "/chat/completions"

    # Unsupported model raises ValueError
    with pytest.raises(ValueError, match="Model không được hỗ trợ"):
        base_client.for_model("unsupported-model-xyz")


def test_cleaner_strips_markdown_code_fences():
    def handler(request: httpx.Request):
        # Model returns JSON wrapped in markdown code fence
        fenced = "```json\n" + json.dumps({"title": "Fenced Title", "points": ["P1"]}) + "\n```"
        return httpx.Response(
            200,
            json={"model": "gemma-test", "choices": [{"message": {"content": fenced}}]},
        )

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "key"}),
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
            json={"model": "qwen-test", "choices": [{"message": {"content": content}}]},
        )

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "key", "MODEL": "qwen-test"}),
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
            uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-super-secret-key"}),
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
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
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
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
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
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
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
    env = uit_env({
        "LLM_PROVIDER": "uit",
        "API_KEY": "uit-llm-key",
    })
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
    """Regression test ensuring backend/__main__.py does not crash and initializes client with os.environ."""
    import backend.__main__ as main_mod

    created_apps = []

    def fake_create_app(*args, **kwargs):
        created_apps.append((args, kwargs))
        from types import SimpleNamespace
        return SimpleNamespace(state=SimpleNamespace(auth=SimpleNamespace()))

    def fake_run(app, **kwargs):
        pass

    monkeypatch.setattr(main_mod, "create_app", fake_create_app)
    monkeypatch.setattr(main_mod.uvicorn, "run", fake_run)
    monkeypatch.setattr(main_mod, "load_dotenv", lambda *a, **kw: None)

    monkeypatch.setenv("DATABASE_URL", "postgresql://folio@localhost/folio")
    # Run with UIT credentials only
    monkeypatch.setenv("LLM_PROVIDER", "uit")
    for name, value in uit_env({}).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("API_KEY", "uit-mock-key")
    monkeypatch.delenv("UPSTAGE_API_KEY", raising=False)

    main_mod.main()
    assert len(created_apps) == 1
    # Client must be properly configured from os.environ
    args, kwargs = created_apps[0]
    assert args[0] == "postgresql://folio@localhost/folio"
    client = args[1]
    assert client is not None
    assert client.provider == "uit"
    assert client.model == "gemma-test"
    # embedding_factory should be None since UPSTAGE_API_KEY was not set
    assert kwargs.get("embedding_factory") is None


def test_os_environ_mapping_accepted_by_configured_client(monkeypatch):
    """Regression test: configured_client(os.environ) must accept os._Environ (Mapping), not just dict."""
    import os
    from collections.abc import Mapping
    from backend.llm.provider import configured_client

    monkeypatch.setenv("LLM_PROVIDER", "uit")
    for name, value in uit_env({}).items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("API_KEY", "uit-token-regression")
    monkeypatch.delenv("UPSTAGE_API_KEY", raising=False)

    assert not isinstance(os.environ, dict)
    assert isinstance(os.environ, Mapping)

    client = configured_client(os.environ)
    assert client is not None
    assert client.provider == "uit"
    assert client.model == "gemma-test"
    assert "gemma-test" in client.models
    assert "qwen-test" in client.models


@pytest.mark.parametrize('provider', ['generic', 'uit', 'upstage'])
def test_upstage_key_does_not_configure_chat_at_unofficial_endpoints(provider):
    env = uit_env({
        "LLM_PROVIDER": provider,
        "UPSTAGE_API_KEY": "upstage-secret-token",
    })
    assert resolve_llm_config(env) is None


@pytest.mark.parametrize('provider,label', [('generic', 'LLM'), ('uit', 'uit'), ('upstage', 'Upstage')])
def test_unofficial_chat_endpoints_keep_using_shared_key(provider, label):
    env = uit_env({
        "LLM_PROVIDER": provider,
        "API_KEY": "chat-token",
        "UPSTAGE_API_KEY": "upstage-token",
    })
    resolved = resolve_llm_config(env)
    assert resolved is not None
    assert resolved["key"] == "chat-token"
    assert resolved["provider"] == label


@pytest.mark.parametrize('base_url,label', [
    ('https://api.upstage.ai/v1', 'Upstage'),
    (TEST_BASE_URL, 'LLM'),
    ('https://api.upstage.ai.example.test/v1', 'LLM'),
])
def test_provider_detection_uses_chat_endpoint(base_url, label):
    resolved = resolve_llm_config({'API_KEY': 'chat-key', 'MODEL': 'test-model',
                                   'BASE_URL': base_url, 'UPSTAGE_API_KEY': 'upstage-key'})
    assert resolved['provider'] == label
    assert resolved['key'] == ('upstage-key' if label == 'Upstage' else 'chat-key')
    assert resolved['models'] == ['test-model']


@pytest.mark.parametrize('chat_key', [None, 'legacy-chat-key'])
def test_official_upstage_uses_its_key_for_all_registered_models(chat_key):
    config = {
        'LLM_PROVIDER': 'upstage', 'BASE_URL': 'https://api.upstage.ai/v1',
        'MODEL': 'solar-pro4', 'MODELS': 'solar-mini4',
        'MODEL_BASE_URLS': json.dumps({'solar-mini4': 'https://api.upstage.ai:443/v1/'}),
        'UPSTAGE_API_KEY': 'upstage-test-key',
    }
    if chat_key is not None:
        config['API_KEY'] = chat_key
    seen = []

    def handler(request):
        assert request.url == 'https://api.upstage.ai/v1/chat/completions'
        assert request.headers['Authorization'] == 'Bearer upstage-test-key'
        model = json.loads(request.content)['model']
        seen.append(model)
        return httpx.Response(200, json={'model': model, 'choices': [{'message': {
            'content': json.dumps({'title': 'Sample', 'points': []}),
        }}]})

    client = configured_client(config, transport=httpx.MockTransport(handler))
    for current in (client, client.for_model('solar-mini4')):
        assert current.json('Write a title.', 'Sample', TEST_SCHEMA, 'sample')['data']['title'] == 'Sample'
    assert seen == ['solar-pro4', 'solar-mini4']


@pytest.mark.parametrize('url', [
    'http://api.upstage.ai/v1',
    'https://api.upstage.ai:8443/v1',
    'https://api.upstage.ai.example.test/v1',
    'https://api.upstage.ai@other.example.test/v1',
])
def test_upstage_key_is_not_used_with_nonofficial_base_url(url):
    assert configured_client({'LLM_PROVIDER': 'upstage', 'BASE_URL': url,
                              'MODEL': 'solar-pro4', 'UPSTAGE_API_KEY': 'upstage-test-key'}) is None


@pytest.mark.parametrize('model', ['solar-pro4', 'solar-mini4'])
def test_upstage_key_is_not_used_when_registered_model_overrides_origin(model):
    config = {
        'LLM_PROVIDER': 'upstage', 'BASE_URL': 'https://api.upstage.ai/v1',
        'MODEL': 'solar-pro4', 'MODELS': 'solar-mini4',
        'MODEL_BASE_URLS': json.dumps({model: TEST_ALT_BASE_URL}),
        'UPSTAGE_API_KEY': 'upstage-test-key',
    }
    assert configured_client(config) is None
    assert resolve_llm_config({**config, 'API_KEY': 'legacy-chat-key'})['key'] == 'legacy-chat-key'


@pytest.mark.parametrize('provider', ['generic', 'openai', 'uit'])
def test_other_chat_profiles_do_not_use_upstage_key_even_on_official_endpoint(provider):
    config = {'LLM_PROVIDER': provider, 'BASE_URL': 'https://api.upstage.ai/v1',
              'MODEL': 'solar-pro4', 'UPSTAGE_API_KEY': 'upstage-test-key'}
    assert configured_client(config) is None
    assert resolve_llm_config({**config, 'API_KEY': 'chat-key'})['key'] == 'chat-key'


@pytest.mark.parametrize('upstage_key', ['', 'your_upstage_api_key'])
def test_official_upstage_keeps_legacy_key_if_upstage_key_is_not_configured(upstage_key):
    config = {'LLM_PROVIDER': 'upstage', 'BASE_URL': 'https://api.upstage.ai/v1',
              'MODEL': 'solar-pro4', 'UPSTAGE_API_KEY': upstage_key}
    assert configured_client(config) is None
    assert resolve_llm_config({**config, 'API_KEY': 'legacy-chat-key'})['key'] == 'legacy-chat-key'


@pytest.mark.parametrize('provider', ['generic', 'uit', 'upstage'])
@pytest.mark.parametrize('field', ['API_KEY', 'BASE_URL', 'MODEL'])
@pytest.mark.parametrize('value', ['', 'your_value'])
def test_shared_required_settings_reject_missing_and_placeholder_values(provider, field, value):
    config = uit_env({'LLM_PROVIDER': provider, 'API_KEY': 'chat-key', field: value})
    assert configured_client(config) is None


@pytest.mark.parametrize('value', ['invalid', '[]', 'null', '{"extra-test": 4}',
                                   '{"extra-test": "ftp://extra.example.test"}',
                                   '{"extra-test": "https://secret@extra.example.test/v1"}'])
def test_invalid_model_endpoint_mapping_rejected(value):
    config = uit_env({'API_KEY': 'chat-key', 'MODEL_BASE_URLS': value})
    assert configured_client(config) is None


@pytest.mark.parametrize('provider', ['generic', 'uit', 'upstage'])
@pytest.mark.parametrize('response_format', ['json_schema', 'json_object', 'prompting'])
def test_shared_options_apply_when_switching_models(provider, response_format):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={'choices': [{'message': {
            'content': json.dumps({'title': 'Sample', 'points': []}),
        }}]})

    client = configured_client({
        'LLM_PROVIDER': provider, 'API_KEY': 'chat-key', 'MODEL': 'primary-test',
        'BASE_URL': TEST_BASE_URL,
        'MODELS': 'extra-test,primary-test,extra-test',
        'MODEL_BASE_URLS': json.dumps({'extra-test': TEST_ALT_BASE_URL}),
        'TIMEOUT': '45', 'RESPONSE_FORMAT': response_format,
    }, transport=httpx.MockTransport(handler))
    assert client.models == ['primary-test', 'extra-test']
    other = client.for_model('extra-test')
    result = other.json('Write a title.', 'Sample', TEST_SCHEMA, 'sample')
    assert result['data']['title'] == 'Sample'
    assert other.read_timeout == 45
    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == TEST_ALT_BASE_URL + "/chat/completions"
    assert request.headers['Authorization'] == 'Bearer chat-key'
    body = json.loads(request.content)
    assert body['model'] == 'extra-test'
    if response_format == 'prompting':
        assert 'response_format' not in body
        assert 'additionalProperties' in body['messages'][0]['content']
    else:
        assert body['response_format']['type'] == response_format
    with pytest.raises(ValueError):
        client.for_model('unregistered-test')


def test_invalid_url_rejected_in_config():
    """Malformed or invalid scheme URLs in config must be rejected."""
    env = uit_env({
        "LLM_PROVIDER": "uit",
        "API_KEY": "uit-token",
        "BASE_URL": "ftp://invalid.example.test",
    })
    assert resolve_llm_config(env) is None


def test_token_budget_context_length_exceeded_on_huge_prompt():
    """A prompt exceeding UIT's 32,768 token limit raises context_length_exceeded immediately."""
    called = []

    def handler(request: httpx.Request):
        called.append(request)
        return httpx.Response(200, json={})

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
        transport=httpx.MockTransport(handler),
    )
    # 70,000 characters =~ 38,000 tokens (well beyond 32,768 limit)
    huge_prompt = "Dữ liệu kiểm thử ngữ cảnh lớn. " * 2500
    with pytest.raises(ProviderError) as exc:
        client.json(system="", user=huge_prompt, schema=TEST_SCHEMA, name="huge_probe")

    assert exc.value.code == "context_length_exceeded"
    assert "32.768" in str(exc.value)
    assert len(called) == 0  # Pre-empted without unnecessary network call


def test_token_budget_clamps_effective_max_tokens():
    """Effective max_tokens sent in request body is bounded by remaining context window."""
    sent_bodies = []

    def handler(request: httpx.Request):
        body = json.loads(request.content)
        sent_bodies.append(body)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"title": "Bounded", "points": ["P1"]})
                        }
                    }
                ]
            },
        )

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
        transport=httpx.MockTransport(handler),
    )
    # Moderate prompt: ~20,000 characters =~ 11,100 tokens
    # Available completion = 32768 - 11100 - 128 =~ 21540 tokens
    # If user requests maxTokens=30000, it must be clamped to ~21540
    moderate_prompt = "Văn bản mẫu dài vừa phải. " * 800
    client.json(system="", user=moderate_prompt, schema=TEST_SCHEMA, name="clamp_test", maxTokens=30000)

    assert len(sent_bodies) == 1
    requested_max_tokens = sent_bodies[0]["max_tokens"]
    assert requested_max_tokens < 30000
    assert requested_max_tokens > 0
    # Total estimated prompt + max_tokens <= 32768
    from backend.llm.client import estimate_prompt_tokens
    est_prompt = estimate_prompt_tokens(sent_bodies[0]["messages"])
    assert est_prompt + requested_max_tokens <= 32768


def test_structured_output_fallback_on_400_unsupported_parameter():
    """If UIT gateway returns 400 for unsupported response_format, client drops it and retries."""
    attempts = []

    def handler(request: httpx.Request):
        attempts.append(request)
        body = json.loads(request.content)
        if len(attempts) == 1:
            # First attempt sends response_format -> gateway rejects
            assert "response_format" in body
            return httpx.Response(
                400,
                json={
                    "error": {
                        "message": "Unsupported parameter: response_format",
                        "type": "invalid_request_error",
                        "param": "response_format",
                        "code": "unsupported_parameter",
                    }
                },
            )
        # Second attempt without response_format succeeds
        assert "response_format" not in body
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"title": "Fallback OK", "points": ["F1", "F2"]})
                        }
                    }
                ]
            },
        )

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
        transport=httpx.MockTransport(handler),
    )
    res = client.json(system="Hệ thống", user="Người dùng", schema=TEST_SCHEMA, name="test_fallback")
    assert res["data"] == {"title": "Fallback OK", "points": ["F1", "F2"]}
    assert len(attempts) == 2


def test_qwen_thinking_reasoning_content_isolated():
    """Separate reasoning_content field and thinking tags are stripped from output."""
    def handler(request: httpx.Request):
        return httpx.Response(
            200,
            json={
                "model": "qwen-test",
                "choices": [
                    {
                        "message": {
                            "content": "<thought>Suy luận bước 1: Lập dàn ý bài viết...</thought>"
                            + json.dumps({"title": "Trà Shan Tuyết", "points": ["Cổ thụ", "Hà Giang"]}),
                            "reasoning_content": "Deep reasoning trace that must never leak.",
                        }
                    }
                ],
            },
        )

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key", "MODEL": "qwen-test"}),
        transport=httpx.MockTransport(handler),
    )
    res = client.json(system="", user="", schema=TEST_SCHEMA, name="qwen_clean")
    assert res["data"] == {"title": "Trà Shan Tuyết", "points": ["Cổ thụ", "Hà Giang"]}
    assert "reasoning_content" not in res
    assert "Suy luận bước 1" not in str(res["data"])


def test_api_ai_test_rejects_invalid_model_without_silent_fallback(tmp_path):
    """POST /api/ai/test with an invalid model must return 400 ApiError, not silently fall back."""
    from fastapi.testclient import TestClient
    from backend.app import create_app

    def handler(request: httpx.Request):
        return httpx.Response(
            200,
            json={
                "model": "gemma-test",
                "choices": [{"message": {"content": json.dumps({"message": "OK"})}}],
            },
        )

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
        transport=httpx.MockTransport(handler),
    )
    app = create_app(tmp_path / "test-ai-test.sqlite3", ai_client=client)
    test_client = TestClient(app, base_url="http://localhost")
    # Authenticate as admin
    login_res = test_client.post("/api/auth/login", json={"username": "admin", "password": "123"})
    assert login_res.status_code == 200

    # 1. Valid model succeeds
    res_valid = test_client.post("/api/ai/test", json={"model": "gemma-test"})
    assert res_valid.status_code == 200
    assert res_valid.json()["ok"] is True
    assert res_valid.json()["model"] == "gemma-test"

    # 2. Invalid model returns 400 ApiError (not falling back to default)
    res_invalid = test_client.post("/api/ai/test", json={"model": "invalid-model-name"})
    assert res_invalid.status_code == 400
    assert "không được hỗ trợ" in res_invalid.json()["error"]


def test_workflow_repair_multi_step_simulation():
    """Multi-attempt workflow repair: invalid schema on attempt 1 repaired on attempt 2."""
    call_count = 0

    def handler(request: httpx.Request):
        nonlocal call_count
        call_count += 1
        body = json.loads(request.content)
        user_content = body["messages"][1]["content"]

        if call_count == 1:
            # First attempt: missing required 'points'
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": json.dumps({"title": "Chưa có points"})}}]},
            )
        else:
            # Second attempt receives repair context
            assert "repair" in user_content or "Sửa lỗi" in user_content
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {"title": "Đã sửa lỗi", "points": ["Điểm 1", "Điểm 2"]}
                                )
                            }
                        }
                    ]
                },
            )

    client = configured_client(
        uit_env({"LLM_PROVIDER": "uit", "API_KEY": "uit-key"}),
        transport=httpx.MockTransport(handler),
    )

    # Step 1: Initial call raises ProviderError due to missing required 'points'
    with pytest.raises(ProviderError) as exc:
        client.json(system="Hệ thống", user="Viết dàn bài", schema=TEST_SCHEMA, name="repair_sim")

    assert exc.value.code == "invalid_output"
    assert len(exc.value.schema_issues) > 0

    # Step 2: Use repair_data to construct repair context
    repair_payload = repair_data({"topic": "Trà Việt"}, exc.value)
    assert "repair" in repair_payload

    # Step 3: Second call with repair instructions succeeds
    repair_user = f"Sửa lỗi kết quả trước: {json.dumps(repair_payload, ensure_ascii=False)}"
    res2 = client.json(system="Hệ thống", user=repair_user, schema=TEST_SCHEMA, name="repair_sim")
    assert res2["data"] == {"title": "Đã sửa lỗi", "points": ["Điểm 1", "Điểm 2"]}
    assert call_count == 2

