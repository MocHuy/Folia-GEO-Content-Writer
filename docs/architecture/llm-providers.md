# Model configuration

`backend.llm.provider.configured_client(config)` resolves settings through `backend/llm/config.py` and creates `Client`. Workflows keep the existing `Client.json()` contract.

## Environment variables

All chat providers use the same variables. Select `generic`, `uit` or `upstage` with `LLM_PROVIDER` and fill the required settings in the ignored local `.env`. An empty provider selects Upstage only for its official API hostname, otherwise generic. `.env.example` contains placeholders and is not a working API configuration.

```dotenv
LLM_PROVIDER=
BASE_URL=
API_KEY=
MODEL=

# Optional
MODELS=
MODEL_BASE_URLS=
ENABLE_THINKING=
TIMEOUT=
RESPONSE_FORMAT=
```

`BASE_URL`, `MODEL` and a chat credential are required. Use `API_KEY` for most providers, or `UPSTAGE_API_KEY` for official Upstage chat as described below. Empty values and `your_...` placeholders are ignored. `MODEL` selects the default model; `MODELS` lists additional allowed models, separated by commas. Only configured models appear in the registry.

Models share `BASE_URL` unless `MODEL_BASE_URLS` supplies an override. Its value is a JSON object keyed by exact model names, for example `{"second-test":"https://second.example.test/v1"}`. The model must also be registered in `MODEL` or `MODELS`. Invalid URLs or a malformed mapping leave the client unconfigured.

The registry uses one chat credential. Endpoint overrides must accept that same credential.

## Limits and structured output

`TIMEOUT` is measured in seconds; empty or invalid values use 120 seconds. `ENABLE_THINKING` accepts `true`, `1` or `yes` for Qwen models under the UIT profile; thinking is disabled by default.

`RESPONSE_FORMAT` accepts `json_object`, `json_schema` or `prompting` for all providers. The default is `json_object` for UIT and `json_schema` otherwise. The client always supplies the output schema and validates the response. A UIT gateway format rejection can trigger a bounded retry within the request budget.

Token limits, HTTP error handling, reasoning cleanup, validation and workflow repair limits remain active when model configuration changes.

## Credentials and embeddings

With `LLM_PROVIDER=upstage` (explicit or auto-detected), chat prefers `UPSTAGE_API_KEY` if `BASE_URL` and every registered model endpoint use the official HTTPS origin `https://api.upstage.ai` (default port 443). In that setup, omit `API_KEY` if you want one key for both chat and embeddings.

If `UPSTAGE_API_KEY` is absent or any chat endpoint is outside that origin, chat requires `API_KEY`, as do other provider profiles. Embeddings still use only `UPSTAGE_API_KEY`. Missing chat configuration does not fall back to fixture output. Standalone Upstage trial commands retain their own provider settings.

Keep supplied keys, endpoints and model names in the ignored local `.env`. Tests use synthetic endpoints and models with `MockTransport`; they do not read `.env` or call a live service.
