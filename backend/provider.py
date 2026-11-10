"""Provider adapter. Environment is provided explicitly by the application entry point."""
import time
import json
from urllib.parse import urlparse
import httpx
from jsonschema import Draft202012Validator
from .agent.retrieval import POLICY

class ProviderError(ValueError):
    """Only application-authored messages may cross the provider boundary."""
    def __init__(self, code, message, http_status=None, *, details=None, output=None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.details = details or []
        self.output = output

def validate(schema, data, label='LLM output'):
    errors = list(Draft202012Validator(schema).iter_errors(data))
    if errors:
        details = [{'path': '.'.join(map(str, error.path)) or '$', 'rule': error.validator,
                    'expected': error.validator_value} for error in errors[:8]]
        raise ProviderError('invalid_output', 'AI trả kết quả không đúng cấu trúc JSON yêu cầu.',
                            details=details, output=data)
    return data


def repair_data(data, error, output=None):
    import json
    previous = output if output is not None else error.output
    return {**data, 'repair': {'message': str(error), 'errors': error.details,
                             'previous_output': json.dumps(previous, ensure_ascii=False)[:32000] if previous is not None else None}}

class Client:
    def __init__(self, key, model='solar-mini4', base_url='https://api.upstage.ai/v1', transport=None, *, before_request=None):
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
        self.before_request = before_request
        self.provider = 'Upstage' if u.hostname == 'api.upstage.ai' else 'LLM'
        self.models = list(dict.fromkeys([self.model] + (['solar-mini4', 'solar-pro4'] if self.provider == 'Upstage' else [])))

    def for_model(self, model):
        if model not in self.models:
            raise ValueError('Model không được hỗ trợ.')
        return Client(self.key, model, self.base_url, self.transport, before_request=self.before_request)

    def with_budget(self, reserve):
        return Client(self.key, self.model, self.base_url, self.transport, before_request=reserve)

    def json(self, system, user, schema, name, maxTokens=5000):
        start = time.monotonic()
        system += '\nChỉ trả JSON khớp schema, giữ nguyên tên key, không thêm Markdown.\n' + json.dumps(schema, ensure_ascii=False)
        body = {'model': self.model, 'messages': [{'role': 'system', 'content': POLICY + '\n' + system},
                                                {'role': 'user', 'content': user}],
                'temperature': .2, 'max_tokens': maxTokens,
                'response_format': {'type': 'json_schema', 'json_schema': {'name': name, 'strict': True, 'schema': schema}}}
        if self.provider == 'Upstage':
            body['reasoning_effort'] = 'none'
        with httpx.Client(transport=self.transport, timeout=240, follow_redirects=False) as http:
            for attempt in range(3):
                if self.before_request:
                    self.before_request()
                try:
                    response = http.post(self.base_url + '/chat/completions', headers={'Authorization': 'Bearer ' + self.key}, json=body)
                except httpx.TimeoutException:
                    raise ProviderError('timeout', 'Model phản hồi quá chậm; hãy thử lại sau.') from None
                except httpx.HTTPError:
                    raise ProviderError('connection', 'Không kết nối được model; kiểm tra kết nối mạng.') from None
                if response.status_code in (429, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                if response.status_code != 200:
                    messages = {
                        400: 'Model từ chối yêu cầu; cần kiểm tra model hoặc tham số gửi đi.',
                        401: 'API_KEY không hợp lệ hoặc đã hết hiệu lực.',
                        403: 'Tài khoản chưa có quyền sử dụng model này.',
                        429: 'Model đang giới hạn lượt gọi hoặc tài khoản đã hết hạn mức.',
                    }
                    message = messages.get(response.status_code, 'Model không xử lý được yêu cầu; hãy thử lại sau.')
                    raise ProviderError('provider_http', f'{message} (HTTP {response.status_code})', response.status_code)
                try:
                    raw = response.json()
                    message = raw['choices'][0]
                    content = message['message']
                except (KeyError, IndexError, TypeError, ValueError):
                    raise ProviderError('invalid_response', 'Model trả phản hồi thiếu hoặc sai cấu trúc.') from None
                if not isinstance(content, dict):
                    raise ProviderError('invalid_response', 'Model trả phản hồi thiếu hoặc sai cấu trúc.')
                if content.get('tool_calls'):
                    raise ProviderError('tool_call', 'AI yêu cầu thực hiện thao tác ngoài quyền; kết quả đã bị từ chối.')
                if message.get('finish_reason') == 'length':
                    raise ProviderError('token_limit', 'AI đã hết giới hạn token trước khi viết xong kết quả.')
                try:
                    data = json.loads(content['content'])
                except (KeyError, TypeError, ValueError):
                    raise ProviderError('invalid_json', 'AI trả nội dung không đọc được dưới dạng JSON.', output=content.get('content')) from None
                validate(schema, data, name)
                usage = raw.get('usage', {})
                return {'data': data, 'model': raw.get('model', self.model), 'usage': {'inputTokens': usage.get('prompt_tokens', 0), 'outputTokens': usage.get('completion_tokens', 0), 'totalTokens': usage.get('total_tokens', 0), 'requestCount': attempt + 1, 'latencyMs': round((time.monotonic() - start) * 1000)}}
        raise ValueError('Provider thất bại sau retry.')


def configured_client(config, transport=None):
    key = (config.get('API_KEY') or config.get('UPSTAGE_API_KEY') or '').strip()
    if not key:
        return None
    return Client(key, config.get('MODEL') or config.get('UPSTAGE_MODEL', 'solar-mini4'),
                  config.get('BASE_URL') or config.get('UPSTAGE_BASE_URL', 'https://api.upstage.ai/v1'), transport)
