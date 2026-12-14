"""Explicit deployment origins. Importing this module never reads environment files."""
from dataclasses import dataclass
from urllib.parse import urlsplit

from backend.api.errors import ApiError


def normalized_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
        raise ValueError('Origin phải là URL http/https, không có đường dẫn, tài khoản hoặc wildcard.')
    host = parsed.hostname.lower()
    if '*' in host:
        raise ValueError('Origin không được dùng wildcard.')
    if parsed.scheme == 'http' and host not in {'localhost', '127.0.0.1', '::1'}:
        raise ValueError('Domain triển khai phải dùng HTTPS.')
    port = parsed.port
    authority = '[' + host + ']' if ':' in host else host
    if port and port != (443 if parsed.scheme == 'https' else 80):
        authority += ':' + str(port)
    return parsed.scheme + '://' + authority


@dataclass(frozen=True)
class WebSecurity:
    public_origin: str = ''
    extra_origins: tuple = ()

    def __post_init__(self):
        object.__setattr__(self, 'public_origin', normalized_origin(self.public_origin) if self.public_origin else '')
        object.__setattr__(self, 'extra_origins', tuple(normalized_origin(v) for v in self.extra_origins))

    @classmethod
    def from_env(cls, environ):
        return cls(environ.get('PUBLIC_ORIGIN', '').strip(),
                   tuple(v.strip() for v in environ.get('ALLOWED_ORIGINS', '').split(',') if v.strip()))

    def secure_cookie(self, request):
        return self.public_origin.startswith('https://') or request.url.scheme == 'https'

    def check_mutation(self, request):
        if request.method not in ('POST', 'PUT', 'PATCH', 'DELETE'):
            return
        allowed_origins = {v for v in (self.public_origin, *self.extra_origins) if v}
        allowed_hosts = {'localhost', '127.0.0.1', '::1', *(urlsplit(v).hostname for v in allowed_origins)}
        host = urlsplit('//' + request.headers.get('host', '')).hostname
        if host not in allowed_hosts:
            raise ApiError(403, 'Tên miền máy chủ chưa được cấu hình cho ứng dụng.')
        if self.public_origin.startswith('https://') and request.url.scheme != 'https':
            raise ApiError(403, 'Ứng dụng yêu cầu kết nối HTTPS.')
        origin = request.headers.get('origin')
        if origin:
            try:
                value = normalized_origin(origin)
                parsed = urlsplit(value)
                local = (not self.public_origin and parsed.hostname in {'localhost', '127.0.0.1', '::1'}
                         and parsed.port in (5173, 5174, 3001, 3002, request.url.port))
                if value not in allowed_origins and not local:
                    raise ValueError('outside configured origins')
            except ValueError:
                raise ApiError(403, 'Nguồn gửi không được phép.') from None
