"""WordPress.com single-site OAuth. Tokens stay in server memory, never workspace JSON."""

import asyncio
import hashlib
import html
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse

from backend.api.errors import ApiError

API = "https://public-api.wordpress.com"
COOKIE = "folio_wordpress_oauth"


def site_origin(value):
    try:
        parsed = urlsplit(value)
        valid = (parsed.scheme == "https" and parsed.hostname and not parsed.username
                 and not parsed.password and parsed.port in (None, 443)
                 and parsed.path in ("", "/") and not parsed.query and not parsed.fragment)
    except (ValueError, TypeError):
        valid = False
    if not valid:
        raise ApiError(403, "Website xuất bản phải là origin HTTPS được cấu hình rõ ràng.")
    return "https://" + parsed.hostname.lower()


@dataclass(frozen=True)
class WordPressConfig:
    client_id: str = ""
    client_secret: str = field(default="", repr=False)
    redirect_uri: str = "http://localhost:5173/api/wordpress/callback"
    publish_site_id: str = ""
    publish_site_url: str = ""
    allow_fixture_publish: bool = False
    embed_jsonld: bool = True

    @property
    def origin(self):
        if not self.configured:
            return "http://localhost:5173"
        url = urlsplit(self.redirect_uri)
        return f"{url.scheme}://{url.netloc}"

    @property
    def configured(self):
        try:
            url = urlsplit(self.redirect_uri)
            _ = url.port
        except ValueError:
            return False
        return bool(
            self.client_id.isdecimal() and self.client_secret.strip()
            and url.scheme in ("http", "https")
            and url.hostname in ("localhost", "127.0.0.1")
            and not url.username and not url.password
            and url.path == "/api/wordpress/callback"
            and not url.query and not url.fragment
        )


class WordPressConnection:
    def __init__(self, config=None, transport=None):
        self.config = config or WordPressConfig()
        self.transport = transport
        self.lock = threading.RLock()
        self._pending = {}
        self._generation = 0
        self._token = None
        self._site = None
        self._error = None

    def status(self):
        with self.lock:
            return {
                "configured": self.config.configured,
                "connected": self._token is not None,
                "site": dict(self._site) if self._site else None,
                "redirectUri": self.config.redirect_uri,
                "publishSiteUrl": self.config.publish_site_url,
                "publishSiteId": self.config.publish_site_id,
                "error": self._error,
                "sessionOnly": True,
            }

    def start(self, origin):
        if not self.config.configured:
            raise ApiError(503, "Cần cấu hình ứng dụng WordPress.com trước khi kết nối.")
        if origin != self.config.origin:
            raise ApiError(400, f"Mở Folia tại {self.config.origin} để kết nối, hoặc sửa WORDPRESS_REDIRECT_URI cho đúng địa chỉ đang dùng.")
        params = {
            "client_id": self.config.client_id,
            "redirect_uri": self.config.redirect_uri,
            "response_type": "code",
        }
        if self.config.publish_site_url:
            params["blog"] = urlsplit(site_origin(self.config.publish_site_url)).hostname
        state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self.lock:
            self._generation += 1
            self._pending = {state: (hashlib.sha256(nonce.encode()).digest(), time.monotonic() + 600, self._generation)}
            self._error = None
        url = API + "/oauth2/authorize?" + urlencode({**params, "state": state})
        return url, nonce

    def complete(self, params, nonce):
        state = params.get("state", "")
        with self.lock:
            pending = self._pending.get(state)
            if not pending or not nonce or pending[1] < time.monotonic() or not secrets.compare_digest(pending[0], hashlib.sha256(nonce.encode()).digest()):
                raise ApiError(400, "Phiên cấp quyền không hợp lệ hoặc đã hết hạn. Hãy kết nối lại.")
            del self._pending[state]
        if params.get("error"):
            raise ApiError(400, "Bạn đã hủy hoặc WordPress không chấp nhận cấp quyền.")
        code = params.get("code", "")
        if not code or len(code) > 4096:
            raise ApiError(400, "WordPress không trả mã cấp quyền hợp lệ. Hãy kết nối lại.")
        try:
            with httpx.Client(transport=self.transport, timeout=20, follow_redirects=False) as client:
                response = client.post(API + "/oauth2/token", data={
                    "client_id": self.config.client_id,
                    "client_secret": self.config.client_secret,
                    "redirect_uri": self.config.redirect_uri,
                    "code": code,
                    "grant_type": "authorization_code",
                })
                if response.status_code != 200:
                    raise ApiError(502, "WordPress từ chối mã cấp quyền. Kiểm tra cấu hình ứng dụng rồi kết nối lại.")
                token_data = response.json()
                token = token_data.get("access_token", "")
                site_id = str(token_data.get("blog_id", ""))
                if not site_id.isdecimal() or int(site_id) <= 0:
                    raise ApiError(502, "WordPress không trả Site ID (blog_id) hợp lệ cho website đã cấp quyền.")
                if not isinstance(token, str) or not token:
                    raise ApiError(502, "WordPress không trả access token.")
                # Treat the provider token as opaque, but reject whitespace and
                # control characters before placing it in the HTTP header.
                if not re.fullmatch(r"[!-~]{1,4096}", token):
                    raise ApiError(502, "Access token WordPress chứa ký tự không dùng được trong HTTP header hoặc quá dài.")
                response = client.get(API + f"/rest/v1.1/sites/{site_id}", headers={"Authorization": "Bearer " + token})
                if response.status_code != 200:
                    raise ApiError(502, "Đã cấp quyền nhưng chưa đọc được website. Hãy kết nối lại.")
                site = response.json()
                url = str(site.get("URL", ""))
                parsed = urlsplit(url)
                if str(site.get("ID")) != site_id or parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                    raise ApiError(502, "Thông tin website WordPress không hợp lệ.")
                if (self.config.publish_site_id and site_id != self.config.publish_site_id
                        or self.config.publish_site_url and site_origin(url) != site_origin(self.config.publish_site_url)):
                    raise ApiError(403, "Website được cấp quyền không khớp website xuất bản đã cấu hình.")
                if site.get("capabilities", {}).get("edit_posts") is False:
                    raise ApiError(403, "Tài khoản này không có quyền viết bài trên website đã chọn.")
                info = {"id": site_id, "name": html.unescape(re.sub(r"<[^>]*>", "", str(site.get("name") or parsed.hostname)))[:160], "url": url}
        except httpx.HTTPError:
            raise ApiError(502, "Không kết nối được WordPress.com. Hãy thử lại sau.") from None
        except (ValueError, TypeError, AttributeError):
            raise ApiError(502, "WordPress trả dữ liệu không hợp lệ. Hãy kết nối lại.") from None
        with self.lock:
            if pending[2] != self._generation:
                raise ApiError(409, "Phiên kết nối đã bị thay thế hoặc ngắt. Hãy kết nối lại.")
            self._token, self._site, self._error = token, info, None

    def disconnect(self):
        with self.lock:
            self._generation += 1
            self._pending.clear()
            self._token = self._site = self._error = None


def register_wordpress_routes(app, connection):
    @app.get("/api/wordpress")
    async def wordpress_status(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        return connection.status()

    @app.post("/api/wordpress/connect")
    async def wordpress_connect(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        origin = request.headers.get("origin") or str(request.base_url).rstrip("/")
        url, nonce = connection.start(origin)
        response = JSONResponse({"authorizationUrl": url})
        response.set_cookie(COOKIE, nonce, max_age=600, httponly=True, samesite="lax", secure=connection.config.redirect_uri.startswith("https:"), path="/api/wordpress")
        newsroom_id = getattr(request.state, "user", {}).get("newsroomId")
        if newsroom_id:
            response.set_cookie("folio_oauth_newsroom", newsroom_id, max_age=600, httponly=True, samesite="lax", secure=connection.config.redirect_uri.startswith("https:"), path="/api/wordpress/callback")
        return response

    @app.get("/api/wordpress/callback")
    async def wordpress_callback(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        params = dict(request.query_params)
        # Avoid recording the authorization code in Uvicorn's access log.
        request.scope["query_string"] = b"oauth_callback=redacted"
        try:
            await asyncio.to_thread(connection.complete, params, request.cookies.get(COOKIE))
        except ApiError as error:
            with connection.lock:
                connection._error = error.message
        newsroom_id = request.state.user.get("newsroomId")
        destination = f"/#newsrooms/{newsroom_id}/brand" if newsroom_id else "/#brand"
        response = RedirectResponse(connection.config.origin + destination, status_code=303, headers={"Referrer-Policy": "no-referrer"})
        response.delete_cookie(COOKIE, path="/api/wordpress")
        response.delete_cookie("folio_oauth_newsroom", path="/api/wordpress/callback")
        return response

    @app.post("/api/wordpress/disconnect")
    async def wordpress_disconnect(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        connection.disconnect()
        response = JSONResponse(connection.status())
        response.delete_cookie(COOKIE, path="/api/wordpress")
        return response
