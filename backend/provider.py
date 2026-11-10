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

class ProviderError(ValueError):
    """Only application-authored messages may cross the provider boundary."""
    def __init__(self, code, message, http_status=None, diagnostics=None, diagnostic_status=None,
                 schema_issues=None, *, details=None, output=None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.diagnostics = safe_error_identifiers(diagnostics)
        self.schema_issues = schema_issues or []
        self.diagnostic_status = safe_diagnostic_status(diagnostic_status) if diagnostic_status is not None else {
            'state': ('response_received' if http_status is not None else
                      'no_http_response' if code in ('connection', 'timeout', 'timeout_connect',
                          'timeout_read', 'timeout_write', 'timeout_pool') else 'metadata_unavailable'), 'fields': {}}
        self.details = details or []
        self.output = output


# Never pass arbitrary upstream strings (including short strings) into errors.
# Unknown/new identifiers are deliberately omitted until reviewed.
HTTP_ERROR_CODES = frozenset({
    'invalid_request_body', 'invalid_path', 'invalid_api_key', 'api_key_is_blocked',
    'api_key_is_not_allowed', 'data_residency_region_mismatch', 'too_many_requests',
    'usage_limit_exceeded', 'payload_too_large', 'internal_server_error', 'unknown_error',
    'gateway_timeout', 'context_length_exceeded', 'model_not_found',
    'invalid_json_schema', 'unsupported_parameter', 'invalid_value',
})
HTTP_ERROR_TYPES = frozenset({'invalid_request_error', 'authentication_error',
                             'permission_error', 'rate_limit_error', 'server_error'})
HTTP_ERROR_PARAMS = frozenset({'model', 'messages', 'reasoning_effort', 'max_tokens', 'temperature',
    'response_format', 'response_format.json_schema', 'response_format.json_schema.name',
    'response_format.json_schema.strict', 'response_format.json_schema.schema'})


def safe_error_identifiers(error):
    if not isinstance(error, dict):
        return {}
    result = {}
    for key, allowed in (('code', HTTP_ERROR_CODES), ('type', HTTP_ERROR_TYPES), ('param', HTTP_ERROR_PARAMS)):
        value = error.get(key)
        if isinstance(value, str) and value in allowed:
            result[key] = value
    return result


DIAGNOSTIC_STATES = frozenset({'available', 'partial', 'fields_filtered', 'fields_missing',
    'not_json', 'error_object_missing', 'body_too_large', 'not_available', 'no_http_response',
    'response_received', 'metadata_unavailable'})
FIELD_STATES = frozenset({'retained', 'missing', 'null', 'empty', 'wrong_type', 'filtered'})


def safe_diagnostic_status(value):
    if not isinstance(value, dict) or not isinstance(value.get('state'), str) or value['state'] not in DIAGNOSTIC_STATES:
        return {'state': 'not_available', 'fields': {}}
    fields = value.get('fields', {})
    return {'state': value['state'], 'fields': {
        k: v for k, v in fields.items() if k in ('code', 'type', 'param') and isinstance(v, str) and v in FIELD_STATES
    } if isinstance(fields, dict) else {}}


def inspect_http_error(response):
    """Explain empty diagnostics using fixed states; never return upstream text."""
    def result(state, fields=None, identifiers=None):
        return {'identifiers': identifiers or {}, 'status': {'state': state, 'fields': fields or {}}}
    if len(response.content) > 65_536:
        return result('body_too_large')
    try:
        envelope = response.json()
    except (ValueError, RecursionError):
        return result('not_json')
    error = envelope.get('error') if isinstance(envelope, dict) else None
    if not isinstance(error, dict):
        return result('error_object_missing')
    identifiers = safe_error_identifiers(error)
    fields = {}
    for key in ('code', 'type', 'param'):
        if key not in error: fields[key] = 'missing'
        elif error[key] is None: fields[key] = 'null'
        elif not isinstance(error[key], str): fields[key] = 'wrong_type'
        elif not error[key].strip(): fields[key] = 'empty'
        elif key in identifiers: fields[key] = 'retained'
        else: fields[key] = 'filtered'
    state = ('available' if len(identifiers) == 3 else 'partial') if identifiers else (
        'fields_filtered' if any(v in ('filtered', 'wrong_type') for v in fields.values()) else 'fields_missing')
    return result(state, fields, identifiers)


def http_error_diagnostics(response):
    """Compatibility helper for consumers that only need safe identifiers."""
    return inspect_http_error(response)['identifiers']

def safe_schema_issues(issues, schema):
    """Only schema-owned names and numeric indices may appear in diagnostics.

    Unknown instance keys become '*'; neither values nor validation messages
    cross this boundary. Limit output and repair context to 50 diagnostics.
    """
    def nodes(node, depth=0):
        if not isinstance(node, dict) or depth > 20:
            return []
        result = [node]
        ref = node.get('$ref', '')
        if isinstance(ref, str) and ref.startswith('#/'):
            target = schema
            for part in ref[2:].split('/'):
                target = target.get(part.replace('~1', '/').replace('~0', '~'), {}) if isinstance(target, dict) else {}
            result += nodes(target, depth + 1)
        for keyword in ('anyOf', 'oneOf', 'allOf'):
            for child in node.get(keyword, []):
                result += nodes(child, depth + 1)
        return result

    def safe_path(path):
        current, safe = nodes(schema), []
        for part in path.split('/')[1:]:
            if part == '' and path == '/':
                break
            name = part.replace('~1', '/').replace('~0', '~')
            properties = [n['properties'][name] for n in current if name in n.get('properties', {})]
            arrays = [n for n in current if n.get('type') == 'array' or 'items' in n or 'prefixItems' in n]
            if properties:
                safe.append(part)
                current = [child for prop in properties for child in nodes(prop)]
            elif arrays and part.isascii() and part.isdigit() and len(part) <= 10:
                safe.append(part)
                children = []
                for array in arrays:
                    items = array.get('prefixItems', array.get('items'))
                    if isinstance(items, list):
                        items = items[int(part)] if int(part) < len(items) else {}
                    children += nodes(items)
                current = children
            else:
                safe.append('*')
                current = []
        return '/' + '/'.join(safe)
    result = []
    for item in islice(issues, 50):
        keyword = item.get('keyword')
        path = item.get('path')
        if keyword not in Draft202012Validator.VALIDATORS or not isinstance(path, str):
            continue
        path = safe_path(path)
        issue = dict(code='schema_' + keyword, path=path, keyword=keyword)
        if issue not in result:
            result.append(issue)
    return result


def repair_data(data, error, output=None):
    import json
    previous = output if output is not None else error.output
    return {**data, 'repair': {'message': str(error), 'errors': error.details,
                             'previous_output': json.dumps(previous, ensure_ascii=False)[:32000] if previous is not None else None}}


def validate(schema, data, label='LLM output', *, http_status=None, invalid_output_observer=None):
    errors = list(islice(Draft202012Validator(schema).iter_errors(data), 50))
    if errors:
        details = [{'path': '.'.join(map(str, error.path)) or '$', 'rule': error.validator,
                    'expected': error.validator_value} for error in errors[:8]]
        issues = safe_schema_issues([dict(keyword=e.validator, path='/' + '/'.join(
            str(p).replace('~', '~0').replace('/', '~1') for p in e.absolute_path)) for e in errors], schema)
        if invalid_output_observer is not None:
            try:
                invalid_output_observer(data)
            except Exception:
                pass  # Debug recording cannot change validation or repair behavior.
        raise ProviderError('invalid_output', 'AI trả kết quả không đúng cấu trúc JSON yêu cầu.',
                            http_status=http_status, schema_issues=issues, details=details, output=data) from None
    return data


def provider_request_schema(schema):
    """Adapt only the wire copy; the original remains the validation contract.

    Visit schema positions, not literal data in const/enum/default/examples or
    property names. uniqueItems and exactly the non-whitespace pattern remain enforced locally;
    the latter correlated with short outputs in the user's model/config trials.
    """
    result = deepcopy(schema)

    def visit(node):
        if not isinstance(node, dict):
            return
        node.pop('uniqueItems', None)
        if node.get('pattern') == r'\S':
            node.pop('pattern')
        for keyword in ('properties', 'patternProperties', '$defs', 'definitions', 'dependentSchemas'):
            children = node.get(keyword)
            if isinstance(children, dict):
                for child in children.values():
                    visit(child)
        for keyword in ('items', 'additionalItems', 'contains', 'additionalProperties',
                        'unevaluatedItems', 'unevaluatedProperties', 'propertyNames',
                        'not', 'if', 'then', 'else', 'contentSchema'):
            child = node.get(keyword)
            if isinstance(child, list):
                for item in child:
                    visit(item)
            else:
                visit(child)
        for keyword in ('allOf', 'anyOf', 'oneOf', 'prefixItems'):
            for child in node.get(keyword, []):
                visit(child)
        for child in node.get('dependencies', {}).values():
            visit(child)

    visit(result)
    return result

class Client:
    provider = 'Upstage'

    def __init__(self, key, model='solar-mini4', base_url='https://api.upstage.ai/v1', transport=None, *, http_error_observer=None, read_timeout=120, invalid_output_observer=None, before_request=None):
        if isinstance(read_timeout, bool) or not isinstance(read_timeout, (int, float)) or not math.isfinite(read_timeout) or read_timeout <= 0:
            raise ValueError('Read timeout phải là số hữu hạn lớn hơn 0.')
        try:
            u = urlparse(base_url)
            valid = (u.scheme in {'http', 'https'} and u.hostname and u.port != 0
                     and u.username is None and u.password is None and not (u.query or u.fragment))
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise ValueError('Provider URL không hợp lệ.')
        if not key or not isinstance(model, str) or not model.strip() or len(model) > 128:
            raise ValueError('Thiếu API_KEY hoặc MODEL hợp lệ.')
        self.key = key
        self.model = model.strip()
        self.base_url = base_url.rstrip('/')
        self.transport = transport
        self.http_error_observer = http_error_observer
        self.read_timeout = read_timeout
        self.invalid_output_observer = invalid_output_observer
        self.before_request = before_request
        self.provider = 'Upstage' if u.hostname == 'api.upstage.ai' else 'LLM'
        self.models = list(dict.fromkeys([self.model] + (['solar-mini4', 'solar-pro4'] if self.provider == 'Upstage' else [])))
        self.json_calls = 0

    def for_model(self, model):
        if model not in self.models:
            raise ValueError('Model không được hỗ trợ.')
        return Client(self.key, model, self.base_url, self.transport, http_error_observer=self.http_error_observer, read_timeout=self.read_timeout, invalid_output_observer=self.invalid_output_observer, before_request=self.before_request)

    def with_budget(self, reserve):
        return Client(self.key, self.model, self.base_url, self.transport, http_error_observer=self.http_error_observer, read_timeout=self.read_timeout, invalid_output_observer=self.invalid_output_observer, before_request=reserve)

    def json(self, system, user, schema, name, maxTokens=5000):
        self.json_calls += 1  # JSON attempts, not transport retries; fresh client per CLI trial.
        json_attempt = self.json_calls
        start = time.monotonic()
        request_schema = provider_request_schema(schema)
        full_system = system + "\nChỉ trả JSON khớp schema, giữ nguyên tên key, không thêm Markdown.\n" + json.dumps(schema, ensure_ascii=False)
        body = {"model": self.model, "messages": [{"role": "system", "content": POLICY + "\n" + full_system},
                                                {"role": "user", "content": user}],
                "temperature": 0.3, "max_tokens": maxTokens,
                "response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": request_schema}}}
        if self.provider == "Upstage":
            body["reasoning_effort"] = "none"
        with httpx.Client(transport=self.transport, timeout=httpx.Timeout(120, read=self.read_timeout)) as http:
            for attempt in range(3):
                if self.before_request:
                    self.before_request()
                try:
                    response = http.post(self.base_url + "/chat/completions", headers={"Authorization": "Bearer " + self.key}, json=body)
                except (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout) as error:
                    code = {httpx.ConnectTimeout: 'timeout_connect', httpx.ReadTimeout: 'timeout_read',
                            httpx.WriteTimeout: 'timeout_write', httpx.PoolTimeout: 'timeout_pool'}
                    phase = next(value for kind, value in code.items() if isinstance(error, kind))
                    raise ProviderError(phase, 'Upstage vượt thời gian chờ; hãy kiểm tra cấu hình lần thử.') from None
                except httpx.TimeoutException:
                    raise ProviderError('timeout', 'Upstage phản hồi quá chậm; hãy thử lại sau.') from None
                except httpx.HTTPError:
                    raise ProviderError('connection', 'Không kết nối được Upstage; kiểm tra kết nối mạng.') from None
                if response.status_code in (429, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                if response.status_code != 200:
                    diagnostic = inspect_http_error(response)
                    if self.http_error_observer is not None:
                        try:
                            # CLI opt-in only. No request or headers are passed to the observer.
                            self.http_error_observer(response.status_code, response.content)
                        except Exception:
                            pass  # Debug capture must not alter provider errors/retries.
                    messages = {
                        400: 'Upstage từ chối yêu cầu; cần kiểm tra model hoặc tham số gửi đi.',
                        401: 'Khóa API Upstage không hợp lệ hoặc đã hết hiệu lực.',
                        403: 'Tài khoản Upstage chưa có quyền sử dụng model này.',
                        429: 'Upstage đang giới hạn lượt gọi hoặc tài khoản đã hết hạn mức.',
                    }
                    message = messages.get(response.status_code, 'Upstage không xử lý được yêu cầu; hãy thử lại sau.')
                    raise ProviderError('provider_http', f'{message} (HTTP {response.status_code})',
                                        response.status_code, diagnostics=diagnostic['identifiers'],
                                        diagnostic_status=diagnostic['status'])
                try:
                    raw = response.json()
                    message = raw['choices'][0]
                    content = message['message']
                except (KeyError, IndexError, TypeError, ValueError):
                    raise ProviderError('invalid_response', 'Upstage trả phản hồi thiếu hoặc sai cấu trúc.', http_status=200) from None
                if not isinstance(content, dict):
                    raise ProviderError('invalid_response', 'Upstage trả phản hồi thiếu hoặc sai cấu trúc.', http_status=200)
                if content.get('tool_calls'):
                    raise ProviderError('tool_call', 'AI yêu cầu thực hiện thao tác ngoài quyền; kết quả đã bị từ chối.', http_status=200)
                if message.get('finish_reason') == 'length':
                    raise ProviderError('token_limit', 'AI đã hết giới hạn token trước khi viết xong kết quả.', http_status=200)
                try:
                    data = json.loads(content['content'])
                except json.JSONDecodeError as error:
                    if self.invalid_output_observer is not None:
                        try:
                            self.invalid_output_observer.record_invalid_json(
                                content['content'], attempt=json_attempt,
                                parse_position=dict(line=error.lineno, column=error.colno, position=error.pos))
                        except Exception:
                            pass
                    raise ProviderError('invalid_json', 'AI trả nội dung không đọc được dưới dạng JSON.', http_status=200, output=content.get('content')) from None
                except (KeyError, TypeError, ValueError):
                    raise ProviderError('invalid_json', 'AI trả nội dung không đọc được dưới dạng JSON.', http_status=200, output=content.get('content')) from None
                observer = self.invalid_output_observer
                if observer is not None and hasattr(observer, 'record_schema'):
                    observer = lambda value: self.invalid_output_observer.record_schema(value, attempt=json_attempt)
                validate(schema, data, name, http_status=response.status_code,
                         invalid_output_observer=observer)
                usage = raw.get('usage', {})
                return {'data': data, 'model': raw.get('model', self.model), 'usage': {'inputTokens': usage.get('prompt_tokens', 0), 'outputTokens': usage.get('completion_tokens', 0), 'totalTokens': usage.get('total_tokens', 0), 'requestCount': attempt + 1, 'latencyMs': round((time.monotonic() - start) * 1000)}}
        raise ValueError('Provider thất bại sau retry.')

def configured_client(config, transport=None):
    key = (config.get('API_KEY') or config.get('UPSTAGE_API_KEY') or '').strip()
    if not key:
        return None
    return Client(key, config.get('MODEL') or config.get('UPSTAGE_MODEL', 'solar-mini4'),
                  config.get('BASE_URL') or config.get('UPSTAGE_BASE_URL', 'https://api.upstage.ai/v1'), transport)
