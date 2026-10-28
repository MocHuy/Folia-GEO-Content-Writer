"""Provider adapter. Environment is provided explicitly by the application entry point."""
import time
from urllib.parse import urlparse
import httpx
from jsonschema import Draft202012Validator
from .agent.retrieval import POLICY

class ProviderError(ValueError):
    """Only application-authored messages may cross the provider boundary."""
    def __init__(self, code, message, http_status=None):
        super().__init__(message)
        self.code = code
        self.http_status = http_status

def validate(schema, data, label='LLM output'):
    errors = list(Draft202012Validator(schema).iter_errors(data))
    if errors:
        raise ProviderError('invalid_output', 'AI trả kết quả không đúng cấu trúc JSON yêu cầu.')
    return data

class Client:
    provider = 'Upstage'

    def __init__(self, key, model='solar-mini4', base_url='https://api.upstage.ai/v1', transport=None):
        u = urlparse(base_url)
        if u.scheme != 'https' or u.hostname != 'api.upstage.ai' or u.username or u.password or u.query or u.fragment:
            raise ValueError('Provider URL không hợp lệ.')
        self.key = key
        self.model = model
        self.base_url = base_url.rstrip('/')
        self.transport = transport

    def for_model(self, model):
        if model not in ('solar-mini4', 'solar-pro4'):
            raise ValueError('Model không được hỗ trợ.')
        return Client(self.key, model, self.base_url, self.transport)

    def json(self, system, user, schema, name, maxTokens=5000):
        start = time.monotonic()
        with httpx.Client(transport=self.transport, timeout=120) as http:
            for attempt in range(3):
                try:
                    response = http.post(self.base_url + '/chat/completions', headers={'Authorization': 'Bearer ' + self.key}, json={'model': self.model, 'messages': [{'role': 'system', 'content': POLICY + '\n' + system}, {'role': 'user', 'content': user}], 'temperature': 0.3, 'reasoning_effort': 'none', 'max_tokens': maxTokens, 'response_format': {'type': 'json_schema', 'json_schema': {'name': name, 'strict': True, 'schema': schema}}})
                except httpx.TimeoutException:
                    raise ProviderError('timeout', 'Upstage phản hồi quá chậm; hãy thử lại sau.') from None
                except httpx.HTTPError:
                    raise ProviderError('connection', 'Không kết nối được Upstage; kiểm tra kết nối mạng.') from None
                if response.status_code in (429, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                if response.status_code != 200:
                    messages = {
                        400: 'Upstage từ chối yêu cầu; cần kiểm tra model hoặc tham số gửi đi.',
                        401: 'Khóa API Upstage không hợp lệ hoặc đã hết hiệu lực.',
                        403: 'Tài khoản Upstage chưa có quyền sử dụng model này.',
                        429: 'Upstage đang giới hạn lượt gọi hoặc tài khoản đã hết hạn mức.',
                    }
                    message = messages.get(response.status_code, 'Upstage không xử lý được yêu cầu; hãy thử lại sau.')
                    raise ProviderError('provider_http', f'{message} (HTTP {response.status_code})', response.status_code)
                try:
                    import json
                    raw = response.json()
                    message = raw['choices'][0]
                    content = message['message']
                except (KeyError, IndexError, TypeError, ValueError):
                    raise ProviderError('invalid_response', 'Upstage trả phản hồi thiếu hoặc sai cấu trúc.') from None
                if not isinstance(content, dict):
                    raise ProviderError('invalid_response', 'Upstage trả phản hồi thiếu hoặc sai cấu trúc.')
                if content.get('tool_calls'):
                    raise ProviderError('tool_call', 'AI yêu cầu thực hiện thao tác ngoài quyền; kết quả đã bị từ chối.')
                if message.get('finish_reason') == 'length':
                    raise ProviderError('token_limit', 'AI đã hết giới hạn token trước khi viết xong kết quả.')
                try:
                    data = json.loads(content['content'])
                except (KeyError, TypeError, ValueError):
                    raise ProviderError('invalid_json', 'AI trả nội dung không đọc được dưới dạng JSON.') from None
                validate(schema, data, name)
                usage = raw.get('usage', {})
                return {'data': data, 'model': raw.get('model', self.model), 'usage': {'inputTokens': usage.get('prompt_tokens', 0), 'outputTokens': usage.get('completion_tokens', 0), 'totalTokens': usage.get('total_tokens', 0), 'latencyMs': round((time.monotonic() - start) * 1000)}}
        raise ValueError('Provider thất bại sau retry.')
