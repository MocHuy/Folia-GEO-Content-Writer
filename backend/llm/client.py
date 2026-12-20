"""Unified LLM Client supporting UIT internal models, Upstage and OpenAI-compatible gateways."""
import json
import logging
import math
import re
import time
from urllib.parse import urlparse

import httpx

from .cleaner import prepare_json_text
from .config import ModelSpec
from .usage_log import token_counts
from ..agent.retrieval import POLICY
from ..contracts.llm_contracts import (
    ProviderError,
    inspect_http_error,
    provider_request_schema,
    validate,
)


def estimate_prompt_tokens(messages: list) -> int:
    """Conservatively estimate prompt tokens for multilingual (Vietnamese/English) & JSON input."""
    total_chars = 0
    for msg in messages:
        c = msg.get("content", "")
        if isinstance(c, str):
            total_chars += len(c)
    return math.ceil(total_chars / 1.8) + len(messages) * 4


class Client:
    provider = "LLM"

    def __init__(
        self,
        key,
        model="solar-mini4",
        base_url="https://api.upstage.ai/v1",
        transport=None,
        *,
        http_error_observer=None,
        read_timeout=120,
        invalid_output_observer=None,
        before_request=None,
        provider=None,
        models=None,
        spec=None,
        specs=None,
        usage_observer=None,
    ):
        if (
            isinstance(read_timeout, bool)
            or not isinstance(read_timeout, (int, float))
            or not math.isfinite(read_timeout)
            or read_timeout <= 0
        ):
            raise ValueError("Read timeout phải là số hữu hạn lớn hơn 0.")
        try:
            u = urlparse(base_url)
            valid = (
                u.scheme in {"http", "https"}
                and u.hostname
                and u.port != 0
                and u.username is None
                and u.password is None
                and not (u.query or u.fragment)
            )
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise ValueError("Provider URL không hợp lệ.")
        if not key or not isinstance(model, str) or not model.strip() or len(model) > 128:
            raise ValueError("Thiếu API_KEY hoặc MODEL hợp lệ.")

        self.key = key
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.transport = transport
        self.http_error_observer = http_error_observer
        self.read_timeout = read_timeout
        self.invalid_output_observer = invalid_output_observer
        self.before_request = before_request
        self.usage_observer = usage_observer
        self.spec = spec
        self.specs = specs or ({model: spec} if spec else {})

        if provider is not None:
            self.provider = provider
        elif spec and getattr(spec, "provider", None):
            self.provider = spec.provider
        elif u.hostname == "api.upstage.ai":
            self.provider = "Upstage"
        else:
            self.provider = "LLM"

        if models is not None:
            self.models = list(models)
        elif self.specs:
            self.models = list(self.specs.keys())
        else:
            self.models = list(
                dict.fromkeys(
                    [self.model]
                    + (["solar-mini4", "solar-pro4"] if self.provider == "Upstage" else [])
                )
            )

        self.json_calls = 0

    @classmethod
    def from_resolved(cls, resolved: dict, transport=None):
        return cls(
            key=resolved["key"],
            model=resolved["default_model"],
            base_url=resolved["base_url"],
            transport=transport,
            read_timeout=resolved.get("timeout", 120.0),
            provider=resolved["provider"],
            models=resolved["models"],
            spec=resolved["specs"].get(resolved["default_model"]),
            specs=resolved["specs"],
        )

    def for_model(self, model):
        if model not in self.models:
            raise ValueError("Model không được hỗ trợ.")
        spec = self.specs.get(model) if self.specs else None
        base_url = spec.base_url if spec else self.base_url
        provider = spec.provider if spec else self.provider
        return Client(
            self.key,
            model,
            base_url,
            self.transport,
            http_error_observer=self.http_error_observer,
            read_timeout=self.read_timeout,
            invalid_output_observer=self.invalid_output_observer,
            before_request=self.before_request,
            usage_observer=self.usage_observer,
            provider=provider,
            models=self.models,
            spec=spec,
            specs=self.specs,
        )

    def with_budget(self, reserve):
        return Client(
            self.key,
            self.model,
            self.base_url,
            self.transport,
            http_error_observer=self.http_error_observer,
            read_timeout=self.read_timeout,
            invalid_output_observer=self.invalid_output_observer,
            before_request=reserve,
            usage_observer=self.usage_observer,
            provider=self.provider,
            models=self.models,
            spec=self.spec,
            specs=self.specs,
        )

    @property
    def provider_label(self):
        if self.provider == "uit":
            return "UIT LLM"
        return self.provider

    def json(self, system, user, schema, name, maxTokens=5000, *, max_attempts=3, usage_unknown=False, temperature=0.3):
        kwargs = dict(max_attempts=max_attempts, usage_unknown=usage_unknown, temperature=temperature)
        observer = self.usage_observer
        if observer is None:
            return self._json(system, user, schema, name, maxTokens, **kwargs)
        start = time.monotonic()
        event = dict(provider=self._usage_label(self.provider), model=self._usage_label(self.model),
                     operation=self._usage_label(name), status="success", errorCode=None,
                     httpStatus=None, requestCount=0, **token_counts(None))
        try:
            return self._json(system, user, schema, name, maxTokens, event=event, **kwargs)
        except Exception as error:
            event['status'] = 'error' if event['requestCount'] else 'blocked'
            event['errorCode'] = self._usage_label(error.code) if isinstance(error, ProviderError) else 'internal_error'
            raise
        finally:
            event['latencyMs'] = round((time.monotonic() - start) * 1000)
            try:
                observer(event)
            except Exception:
                logging.getLogger(__name__).warning('Không ghi được số liệu lượt gọi model.')

    def _usage_label(self, value):
        if not isinstance(value, str):
            return 'unknown'
        return re.sub(r'[^\w .:/-]', '_', value.replace(self.key, 'redacted'))[:128] or 'unknown'

    def _post(self, http, target, body, event):
        if event is not None:
            event['requestCount'] += 1
            event['httpStatus'] = None
        response = http.post(target, headers={"Authorization": "Bearer " + self.key}, json=body)
        if event is not None:
            event['httpStatus'] = response.status_code
        return response

    def _json(self, system, user, schema, name, maxTokens, *, max_attempts, usage_unknown, temperature, event=None):
        if name == 'geo_verify_claims' and self.provider.lower() != 'upstage' and self.model not in {'fixture', 'offline-fixture'}:
            raise ProviderError('upstage_unconfigured', 'Đối chiếu bằng chứng cần cấu hình Upstage.')
        self.json_calls += 1
        json_attempt = self.json_calls
        start = time.monotonic()
        request_schema = provider_request_schema(schema)
        full_system = (
            system
            + "\nChỉ trả JSON khớp schema, giữ nguyên tên key, không thêm Markdown.\n"
            + json.dumps(schema, ensure_ascii=False)
        )
        if name.startswith('research_'):
            full_system = system + '\nReturn only JSON matching the schema. Keep keys unchanged; no Markdown.\n' + json.dumps(schema)

        spec_max_tokens = getattr(self.spec, "max_tokens", 32768) if self.spec else 32768
        messages = [
            {"role": "system", "content": POLICY + "\n" + full_system},
            {"role": "user", "content": user},
        ]

        if self.provider == "uit":
            # Conservative token budget: total input + output tokens must not exceed 32,768.
            est_prompt_tokens = estimate_prompt_tokens(messages)
            safety_reserve = 128
            available_completion = spec_max_tokens - est_prompt_tokens - safety_reserve
            if available_completion <= 0:
                raise ProviderError(
                    "context_length_exceeded",
                    "Đầu vào vượt quá giới hạn tổng ngữ cảnh 32.768 token của UIT LLM.",
                )
            effective_max_tokens = min(maxTokens, available_completion)
            effective_max_tokens = max(1, effective_max_tokens)
        else:
            effective_max_tokens = min(maxTokens, spec_max_tokens)

        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": effective_max_tokens,
            "stream": False,
        }

        if self.provider == "Upstage":
            body["reasoning_effort"] = "none"
        elif self.provider == "uit":
            if "qwen" in self.model.lower():
                enable_thinking = (
                    getattr(self.spec, "enable_thinking", False) if self.spec else False
                )
                body["chat_template_kwargs"] = {"enable_thinking": enable_thinking}

        default_format = "json_object" if self.provider == "uit" else "json_schema"
        fmt = self.spec.response_format_type if self.spec else default_format
        if fmt == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": request_schema},
            }
        elif fmt == "json_object":
            body["response_format"] = {"type": "json_object"}

        provider_lbl = self.provider_label

        with httpx.Client(
            transport=self.transport,
            timeout=httpx.Timeout(120, read=self.read_timeout),
        ) as http:
            for attempt in range(max_attempts):
                if self.before_request:
                    self.before_request()
                try:
                    response = self._post(http, self.base_url + "/chat/completions", body, event)
                    # Gateways may canonicalize the endpoint with a redirect.
                    # Preserve POST and credentials only on the same HTTPS origin.
                    for _ in range(3):
                        if response.status_code not in (301, 302, 307, 308):
                            break
                        location = response.headers.get('location')
                        if not location:
                            break
                        target = response.url.join(location)
                        origin = httpx.URL(self.base_url)
                        if (target.scheme != 'https' or
                                (target.host, target.port) != (origin.host, origin.port)):
                            break
                        response = self._post(http, target, body, event)
                except (
                    httpx.ConnectTimeout,
                    httpx.ReadTimeout,
                    httpx.WriteTimeout,
                    httpx.PoolTimeout,
                ) as error:
                    if self.before_request is not None and attempt < 2:
                        time.sleep((2, 5)[attempt])
                        continue
                    code = {
                        httpx.ConnectTimeout: "timeout_connect",
                        httpx.ReadTimeout: "timeout_read",
                        httpx.WriteTimeout: "timeout_write",
                        httpx.PoolTimeout: "timeout_pool",
                    }
                    phase = next(value for kind, value in code.items() if isinstance(error, kind))
                    err = ProviderError(
                        phase, f"{provider_lbl} vượt thời gian chờ; hãy kiểm tra cấu hình lần thử."
                    )
                    err.request_count = attempt + 1
                    err.transport_retried = attempt > 0
                    raise err from None
                except httpx.TimeoutException:
                    if self.before_request is not None and attempt < 2:
                        time.sleep((2, 5)[attempt])
                        continue
                    err = ProviderError(
                        "timeout", f"{provider_lbl} phản hồi quá chậm; hãy thử lại sau."
                    )
                    err.request_count = attempt + 1
                    err.transport_retried = attempt > 0
                    raise err from None
                except (httpx.ConnectError, httpx.NetworkError):
                    if self.before_request is not None and attempt < 2:
                        time.sleep((2, 5)[attempt])
                        continue
                    if self.provider == "uit":
                        err = ProviderError(
                            "connection",
                            "Không kết nối được dịch vụ UIT LLM (chỉ truy cập được trong mạng nội bộ UIT); kiểm tra kết nối mạng.",
                        )
                    else:
                        err = ProviderError(
                            "connection", f"Không kết nối được {provider_lbl}; kiểm tra kết nối mạng."
                        )
                    err.request_count = attempt + 1
                    err.transport_retried = attempt > 0
                    raise err from None
                except httpx.HTTPError:
                    if self.before_request is not None and attempt < 2:
                        time.sleep((2, 5)[attempt])
                        continue
                    err = ProviderError(
                        "connection", f"Không kết nối được {provider_lbl}; kiểm tra kết nối mạng."
                    )
                    err.request_count = attempt + 1
                    err.transport_retried = attempt > 0
                    raise err from None

                if response.status_code in (429, 502, 503, 504) and attempt + 1 < max_attempts:
                    time.sleep(2**attempt)
                    continue

                if response.status_code != 200:
                    diagnostic = inspect_http_error(response)
                    if self.http_error_observer is not None:
                        try:
                            self.http_error_observer(response.status_code, response.content)
                        except Exception:
                            pass

                    # Bounded fallback: if UIT gateway rejects response_format (400),
                    # retry with JSON prompting in system instructions without response_format.
                    if (
                        response.status_code == 400
                        and self.provider == "uit"
                        and "response_format" in body
                        and attempt + 1 < max_attempts
                    ):
                        is_unsupported_format = (
                            diagnostic["identifiers"].get("param") in ("response_format", "response_format.json_schema")
                            or diagnostic["identifiers"].get("code") in ("unsupported_parameter", "invalid_json_schema")
                            or b"response_format" in response.content
                        )
                        if is_unsupported_format:
                            body.pop("response_format", None)
                            continue

                    if self.provider == "uit":
                        messages = {
                            400: "UIT LLM từ chối yêu cầu; cần kiểm tra model hoặc tham số gửi đi.",
                            401: "Khóa API UIT LLM không hợp lệ hoặc đã hết hiệu lực.",
                            403: "Tài khoản UIT LLM chưa có quyền sử dụng model này.",
                            429: "UIT LLM đang giới hạn lượt gọi hoặc hệ thống quá tải.",
                        }
                    else:
                        messages = {
                            400: f"{self.provider} từ chối yêu cầu; cần kiểm tra model hoặc tham số gửi đi.",
                            401: f"Khóa API {self.provider} không hợp lệ hoặc đã hết hiệu lực.",
                            403: f"Tài khoản {self.provider} chưa có quyền sử dụng model này.",
                            429: f"{self.provider} đang giới hạn lượt gọi hoặc tài khoản đã hết hạn mức.",
                        }

                    message = messages.get(
                        response.status_code,
                        f"{provider_lbl} không xử lý được yêu cầu; hãy thử lại sau.",
                    )
                    err = ProviderError(
                        "provider_http",
                        f"{message} (HTTP {response.status_code})",
                        response.status_code,
                        diagnostics=diagnostic["identifiers"],
                        diagnostic_status=diagnostic["status"],
                    )
                    err.request_count = attempt + 1
                    err.transport_retried = attempt > 0
                    raise err

                try:
                    raw = response.json()
                    if event is not None and isinstance(raw, dict):
                        event.update(token_counts(raw.get("usage")))
                    choice = raw["choices"][0]
                    content = choice["message"]
                except (KeyError, IndexError, TypeError, ValueError):
                    raise ProviderError(
                        "invalid_response",
                        f"{provider_lbl} trả phản hồi thiếu hoặc sai cấu trúc.",
                        http_status=200,
                    ) from None

                if not isinstance(content, dict):
                    raise ProviderError(
                        "invalid_response",
                        f"{provider_lbl} trả phản hồi thiếu hoặc sai cấu trúc.",
                        http_status=200,
                    )
                if content.get("tool_calls"):
                    raise ProviderError(
                        "tool_call",
                        "AI yêu cầu thực hiện thao tác ngoài quyền; kết quả đã bị từ chối.",
                        http_status=200,
                    )
                if choice.get("finish_reason") == "length":
                    raise ProviderError(
                        "token_limit",
                        "AI đã hết giới hạn token trước khi viết xong kết quả.",
                        http_status=200,
                    )

                raw_text = content.get("content", "")
                if not isinstance(raw_text, str):
                    raise ProviderError(
                        "invalid_response",
                        f"{provider_lbl} trả nội dung không phải chuỗi văn bản.",
                        http_status=200,
                    )

                # Redact any accidental credential echo before recording or returning
                safe_raw_text = raw_text.replace(self.key, "[REDACTED]") if (self.key and isinstance(raw_text, str)) else raw_text

                # Preprocess: strip thinking tags (<think>...</think>, <thought>...</thought>) and markdown code block fences
                prepared_text = prepare_json_text(safe_raw_text)

                try:
                    data = json.loads(prepared_text)
                except json.JSONDecodeError as error:
                    if self.invalid_output_observer is not None:
                        try:
                            self.invalid_output_observer.record_invalid_json(
                                safe_raw_text,
                                attempt=json_attempt,
                                parse_position=dict(
                                    line=error.lineno, column=error.colno, position=error.pos
                                ),
                            )
                        except Exception:
                            pass
                    raise ProviderError(
                        "invalid_json",
                        "AI trả nội dung không đọc được dưới dạng JSON.",
                        http_status=200,
                        output=safe_raw_text,
                    ) from None
                except (KeyError, TypeError, ValueError):
                    raise ProviderError(
                        "invalid_json",
                        "AI trả nội dung không đọc được dưới dạng JSON.",
                        http_status=200,
                        output=safe_raw_text,
                    ) from None

                observer = self.invalid_output_observer
                if observer is not None and hasattr(observer, "record_schema"):
                    observer = lambda value: self.invalid_output_observer.record_schema(
                        value, attempt=json_attempt
                    )
                validate(
                    schema,
                    data,
                    name,
                    http_status=response.status_code,
                    invalid_output_observer=observer,
                )
                usage = raw.get("usage") or {}
                missing_usage = None if usage_unknown else 0
                return {
                    "data": data,
                    "model": raw.get("model", self.model),
                    "usage": {
                        "inputTokens": usage.get("prompt_tokens", missing_usage),
                        "outputTokens": usage.get("completion_tokens", missing_usage),
                        "totalTokens": usage.get("total_tokens", missing_usage),
                        "requestCount": attempt + 1,
                        "latencyMs": round((time.monotonic() - start) * 1000),
                    },
                }
        raise ValueError("Provider thất bại sau retry.")
