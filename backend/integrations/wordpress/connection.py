"""WordPress.com OAuth and self-hosted WordPress (Application Password) connections.

Tokens and Application Passwords are never exposed in workspace JSON or API responses.
When persistent storage is enabled (managed PostgreSQL / explicit persist_credentials),
credentials are authenticated-encrypted at rest in a per-newsroom table.
"""

import asyncio
import base64
import hashlib
import hmac
import html
import json
import re
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse

from backend.api.errors import ApiError
from backend.api.routers.dependencies import parse_body
from backend.contracts.llm_contracts import ProviderError
from backend.domains.knowledge.research_fetch import public_addresses
from backend.shared.crypto_utils import digest, now

API = "https://public-api.wordpress.com"
COOKIE = "folio_wordpress_oauth"
SITE_COOKIE = "folio_wordpress_site_auth"
_FOLIA_WP_APP_ID = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://folia.pics/wordpress-connector"))
_SAFE_RETURN_HASH = re.compile(r"^[a-zA-Z0-9/_-]{1,200}$")
_WORDPRESS_TABLE_SQL = """CREATE TABLE IF NOT EXISTS wordpress_connection (
    id TEXT PRIMARY KEY,
    mode TEXT NOT NULL,
    site_json TEXT NOT NULL,
    secret_enc TEXT NOT NULL,
    updated_at TEXT NOT NULL
)"""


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


def normalize_self_hosted_origin(value):
    raw = str(value or "").strip()
    if not raw:
        raise ApiError(400, "Nhập địa chỉ website WordPress (ví dụ https://tenmiencuaban.com).")
    if "://" not in raw:
        raw = "https://" + raw
    try:
        parsed = urlsplit(raw)
    except ValueError:
        raise ApiError(400, "Địa chỉ website không hợp lệ.") from None
    if parsed.scheme != "https":
        raise ApiError(400, "Website WordPress cần dùng HTTPS (https://...).")
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ApiError(400, "Địa chỉ website không được chứa tài khoản hoặc cổng tùy chỉnh.")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise ApiError(400, "Nhập địa chỉ trang chủ dạng https://tenmiencuaban.com (không kèm /wp-admin hay đường dẫn phụ).")
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or "." not in host or host in ("localhost", "127.0.0.1"):
        raise ApiError(400, "Nhập tên miền công khai hợp lệ (ví dụ https://tenmiencuaban.com).")
    return "https://" + host


def _derive_keys(secret: str) -> tuple[bytes, bytes]:
    base = secret.encode("utf-8")
    enc_key = hashlib.sha256(b"folia-wp-enc-v1:" + base).digest()
    mac_key = hashlib.sha256(b"folia-wp-mac-v1:" + base).digest()
    return enc_key, mac_key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest())
        counter += 1
    return bytes(out[:length])


def _credential_cipher(master_key: str) -> Fernet:
    key = hashlib.sha256(b"folia-wp-fernet-v2:" + master_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_credential(secret_text: str, master_key: str) -> str:
    return "v2:" + _credential_cipher(master_key).encrypt(secret_text.encode("utf-8")).decode("ascii")


def decrypt_credential(blob: str, master_key: str) -> str | None:
    if isinstance(blob, str) and blob.startswith("v2:"):
        try:
            return _credential_cipher(master_key).decrypt(blob[3:].encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeError, ValueError):
            return None
    # Existing connections stay readable until their owner reconnects.
    if not isinstance(blob, str) or not blob.startswith("v1:"):
        return None
    try:
        raw = base64.urlsafe_b64decode(blob[3:].encode("ascii"))
    except (ValueError, TypeError):
        return None
    if len(raw) < 48:
        return None
    nonce, tag, ciphertext = raw[:16], raw[16:48], raw[48:]
    enc_key, mac_key = _derive_keys(master_key)
    expected = hmac.new(mac_key, b"v1" + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        return None
    stream = _keystream(enc_key, nonce, len(ciphertext))
    try:
        return bytes(a ^ b for a, b in zip(ciphertext, stream)).decode("utf-8")
    except UnicodeDecodeError:
        return None


def _clean_site_name(value, fallback):
    cleaned = html.unescape(re.sub(r"<[^>]*>", "", str(value or ""))).strip()
    return (cleaned or fallback)[:160]


@dataclass(frozen=True)
class WordPressConfig:
    client_id: str = ""
    client_secret: str = field(default="", repr=False)
    redirect_uri: str = "http://localhost:5174/api/wordpress/callback"
    publish_site_id: str = ""
    publish_site_url: str = ""
    allow_fixture_publish: bool = False
    embed_jsonld: bool = True
    allow_any_site: bool = False
    credential_key: str = field(default="", repr=False)
    persist_credentials: bool = False

    @property
    def origin(self):
        if not self.configured:
            return "http://localhost:5174"
        url = urlsplit(self.redirect_uri)
        return f"{url.scheme}://{url.netloc}"

    @property
    def configured(self):
        try:
            url = urlsplit(self.redirect_uri)
            _ = url.port
        except ValueError:
            return False
        local = url.hostname in ("localhost", "127.0.0.1") and url.scheme in ("http", "https")
        remote = url.scheme == "https" and bool(url.hostname) and "." in url.hostname
        return bool(
            self.client_id.isdecimal() and self.client_secret.strip()
            and (local or remote)
            and not url.username and not url.password
            and url.path == "/api/wordpress/callback"
            and not url.query and not url.fragment
        )

    @property
    def effective_credential_key(self) -> str:
        return (self.credential_key or self.client_secret).strip()


class WordPressConnection:
    def __init__(self, config=None, transport=None, store=None):
        self.config = config or WordPressConfig()
        self.transport = transport
        self.store = store
        self.lock = threading.RLock()
        self._pending = {}
        self._pending_return = {}
        self._pending_site = {}
        self._generation = 0
        self._token = None
        self._site = None
        self._error = None
        self._db_updated_at = None
        self._last_sync_at = 0.0
        self._table_ready = False

    @property
    def _persists(self) -> bool:
        if self.store is None:
            return False
        key = self.config.effective_credential_key
        if not key:
            return False
        return bool(self.config.persist_credentials or getattr(self.store, "managed_schema", False))

    def _ensure_table(self, db):
        if not self._table_ready:
            db.execute(_WORDPRESS_TABLE_SQL)
            self._table_ready = True

    def ensure_loaded(self, *, force: bool = False):
        if not self._persists:
            return
        now_mono = time.monotonic()
        with self.lock:
            if not force and self._last_sync_at > 0:
                ttl = 60.0 if self._token is not None else 15.0
                if (now_mono - self._last_sync_at) < ttl:
                    return
        try:
            with self.store.connect() as db:
                self._ensure_table(db)
                row = db.execute(
                    "SELECT mode, site_json, secret_enc, updated_at FROM wordpress_connection WHERE id=?",
                    ("primary",),
                ).fetchone()
        except Exception:
            return
        with self.lock:
            self._last_sync_at = time.monotonic()
            if not row:
                if self._db_updated_at is not None:
                    self._token = None
                    self._site = None
                    self._db_updated_at = None
                return
            mode, site_json, secret_enc, updated_at = row
            updated_key = str(updated_at)
            if self._token is not None and self._db_updated_at == updated_key:
                return
            token = decrypt_credential(secret_enc, self.config.effective_credential_key)
            if not token:
                return
            try:
                site = json.loads(site_json) if isinstance(site_json, str) else dict(site_json)
            except (ValueError, TypeError):
                return
            if not isinstance(site, dict) or not site.get("id") or not site.get("url"):
                return
            site.setdefault("mode", mode or "wpcom")
            self._token = token
            self._site = site
            self._error = None
            self._db_updated_at = updated_key

    def _persist_current(self, token: str, site: dict):
        if not self._persists:
            return
        mode = site.get("mode") or "wpcom"
        encrypted = encrypt_credential(token, self.config.effective_credential_key)
        stamped = now()
        with self.store.connect() as db:
            self._ensure_table(db)
            db.execute(
                """INSERT INTO wordpress_connection (id, mode, site_json, secret_enc, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT (id) DO UPDATE SET
                     mode=excluded.mode,
                     site_json=excluded.site_json,
                     secret_enc=excluded.secret_enc,
                     updated_at=excluded.updated_at""",
                ("primary", mode, json.dumps(site, ensure_ascii=False), encrypted, stamped),
            )
            row = db.execute("SELECT updated_at FROM wordpress_connection WHERE id=?", ("primary",)).fetchone()
        self._db_updated_at = str(row[0]) if row else stamped
        self._last_sync_at = time.monotonic()

    def _delete_persisted(self):
        if not self._persists:
            return
        try:
            with self.store.connect() as db:
                self._ensure_table(db)
                db.execute("DELETE FROM wordpress_connection WHERE id=?", ("primary",))
        except Exception:
            pass
        self._db_updated_at = None
        self._last_sync_at = time.monotonic()

    def mode(self) -> str:
        with self.lock:
            return (self._site or {}).get("mode", "wpcom")

    def auth_header(self) -> str | None:
        with self.lock:
            if not self._token:
                return None
            if (self._site or {}).get("mode") == "self_hosted":
                return "Basic " + self._token
            return "Bearer " + self._token

    def status(self):
        self.ensure_loaded()
        with self.lock:
            site = dict(self._site) if self._site else None
            return {
                "configured": self.config.configured,
                "connected": self._token is not None,
                "mode": (site.get("mode", "wpcom") if site else None),
                "site": site,
                "redirectUri": self.config.redirect_uri,
                "publishSiteUrl": "" if self.config.allow_any_site else self.config.publish_site_url,
                "publishSiteId": "" if self.config.allow_any_site else self.config.publish_site_id,
                "allowAnySite": self.config.allow_any_site,
                "supportsSelfHosted": bool(self.config.allow_any_site or self.config.publish_site_url),
                "error": self._error,
                "sessionOnly": not self._persists,
            }

    def start(self, origin, *, return_hash: str = "", blog: str = ""):
        if not self.config.configured:
            raise ApiError(503, "Cần cấu hình ứng dụng WordPress.com trước khi kết nối.")
        if origin != self.config.origin:
            raise ApiError(400, f"Mở Folia tại {self.config.origin} để kết nối, hoặc sửa WORDPRESS_REDIRECT_URI cho đúng địa chỉ đang dùng.")
        params = {
            "client_id": self.config.client_id,
            "redirect_uri": self.config.redirect_uri,
            "response_type": "code",
        }
        if not self.config.allow_any_site and self.config.publish_site_url:
            params["blog"] = urlsplit(site_origin(self.config.publish_site_url)).hostname
        elif blog:
            params["blog"] = urlsplit(normalize_self_hosted_origin(blog)).hostname
        safe_return = return_hash.lstrip("#/") if isinstance(return_hash, str) else ""
        if safe_return and not _SAFE_RETURN_HASH.fullmatch(safe_return):
            safe_return = ""
        state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self.lock:
            self._generation += 1
            self._pending = {
                state: (hashlib.sha256(nonce.encode()).digest(), time.monotonic() + 600, self._generation)
            }
            self._pending_return = {state: safe_return}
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
            return_hash = self._pending_return.pop(state, "")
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
                if not self.config.allow_any_site:
                    if (self.config.publish_site_id and site_id != self.config.publish_site_id
                            or self.config.publish_site_url and site_origin(url) != site_origin(self.config.publish_site_url)):
                        raise ApiError(403, "Website được cấp quyền không khớp website xuất bản đã cấu hình.")
                if site.get("capabilities", {}).get("edit_posts") is False:
                    raise ApiError(403, "Tài khoản này không có quyền viết bài trên website đã chọn.")
                info = {
                    "id": site_id,
                    "name": _clean_site_name(site.get("name"), parsed.hostname),
                    "url": url,
                    "mode": "wpcom",
                }
        except httpx.HTTPError:
            raise ApiError(502, "Không kết nối được WordPress.com. Hãy thử lại sau.") from None
        except (ValueError, TypeError, AttributeError):
            raise ApiError(502, "WordPress trả dữ liệu không hợp lệ. Hãy kết nối lại.") from None
        with self.lock:
            if pending[2] != self._generation:
                raise ApiError(409, "Phiên kết nối đã bị thay thế hoặc ngắt. Hãy kết nối lại.")
            self._token, self._site, self._error = token, info, None
            self._persist_current(token, info)
        return return_hash

    def connect_self_hosted(self, site_url: str, username: str, app_password: str):
        origin = normalize_self_hosted_origin(site_url)
        if not self.config.allow_any_site:
            if not self.config.publish_site_url or site_origin(self.config.publish_site_url) != origin:
                raise ApiError(403, "Website này không nằm trong danh sách được phép kết nối.")
        clean_user = str(username or "").strip()
        if not clean_user or len(clean_user) > 200 or ":" in clean_user or any(ord(c) < 32 for c in clean_user):
            raise ApiError(400, "Nhập tên đăng nhập WordPress hợp lệ.")
        clean_pass = re.sub(r"\s+", "", str(app_password or "").strip())
        if len(clean_pass) < 8 or len(clean_pass) > 200 or not re.fullmatch(r"[!-~]+", clean_pass):
            raise ApiError(400, "Nhập Mật khẩu ứng dụng (Application Password) hợp lệ.")
        hostname = urlsplit(origin).hostname or ""
        if self.transport is None:
            try:
                public_addresses(hostname)
            except ProviderError as err:
                raise ApiError(403, err.message) from None
        basic_token = base64.b64encode(f"{clean_user}:{clean_pass}".encode("utf-8")).decode("ascii")
        headers = {"Authorization": "Basic " + basic_token, "Accept": "application/json"}
        try:
            with httpx.Client(transport=self.transport, timeout=15, trust_env=False, follow_redirects=False) as client:
                me_res = client.get(origin + "/wp-json/wp/v2/users/me", params={"context": "edit"}, headers=headers)
                if me_res.status_code in (301, 302, 307, 308):
                    raise ApiError(400, "Website đang chuyển hướng sang địa chỉ khác. Hãy nhập đúng địa chỉ chính thức (có hoặc không có www).")
                if me_res.status_code in (401, 403):
                    raise ApiError(401, "Sai tên đăng nhập hoặc Mật khẩu ứng dụng WordPress, hoặc tài khoản không có quyền truy cập REST API.")
                if me_res.status_code == 404:
                    raise ApiError(400, "Không tìm thấy WP REST API (/wp-json/wp/v2) trên website này. Kiểm tra lại địa chỉ hoặc bật Đường dẫn tĩnh trong WordPress.")
                if me_res.status_code != 200:
                    raise ApiError(502, "Website WordPress phản hồi lỗi khi xác thực. Hãy thử lại sau.")
                me = me_res.json()
                if not isinstance(me, dict) or not str(me.get("id", "")).isdecimal():
                    raise ApiError(502, "Website không trả thông tin tài khoản WordPress hợp lệ.")
                caps = me.get("capabilities")
                if isinstance(caps, dict) and caps.get("edit_posts") is False:
                    raise ApiError(403, "Tài khoản WordPress này không có quyền tạo hoặc sửa bài viết.")
                site_name = hostname
                try:
                    root_res = client.get(origin + "/wp-json", params={"_fields": "name,url"}, headers={"Accept": "application/json"})
                    if root_res.status_code == 200:
                        root_data = root_res.json()
                        if isinstance(root_data, dict):
                            site_name = _clean_site_name(root_data.get("name"), hostname)
                except (httpx.HTTPError, ValueError, TypeError):
                    pass
        except httpx.HTTPError:
            raise ApiError(502, "Không kết nối được tới website WordPress. Kiểm tra lại tên miền và chứng chỉ HTTPS.") from None
        except (ValueError, TypeError):
            raise ApiError(502, "Website không trả dữ liệu JSON hợp lệ của WordPress REST API.") from None
        site_id = "wp-" + digest(origin)[:16]
        info = {
            "id": site_id,
            "name": site_name,
            "url": origin,
            "mode": "self_hosted",
            "username": clean_user,
        }
        with self.lock:
            self._generation += 1
            self._pending.clear()
            self._pending_return.clear()
            self._pending_site.clear()
            self._token, self._site, self._error = basic_token, info, None
            self._persist_current(basic_token, info)
        return self.status()

    def start_site_authorize(self, origin: str, site_url: str, *, return_hash: str = ""):
        target_origin = normalize_self_hosted_origin(site_url)
        hostname = urlsplit(target_origin).hostname or ""
        if hostname.endswith(".wordpress.com"):
            if not self.config.configured:
                raise ApiError(503, "Blog WordPress.com dùng liên kết miễn phí qua WordPress.com nhưng máy chủ chưa cấu hình ứng dụng WordPress.com.")
            url, nonce = self.start(origin, return_hash=return_hash, blog=target_origin)
            return url, nonce, "wpcom"
        if not self.config.allow_any_site:
            if not self.config.publish_site_url or site_origin(self.config.publish_site_url) != target_origin:
                raise ApiError(403, "Website này không nằm trong danh sách được phép kết nối.")
        parsed_origin = urlsplit(origin)
        if parsed_origin.scheme not in ("http", "https") or not parsed_origin.hostname:
            raise ApiError(400, "Địa chỉ Folia hiện tại không hợp lệ.")
        clean_origin = f"{parsed_origin.scheme}://{parsed_origin.netloc}"
        if self.transport is None:
            try:
                public_addresses(hostname)
            except ProviderError as err:
                raise ApiError(403, err.message) from None
        auth_endpoint = target_origin + "/wp-admin/authorize-application.php"
        try:
            with httpx.Client(transport=self.transport, timeout=12, trust_env=False, follow_redirects=False) as client:
                root_res = client.get(target_origin + "/wp-json", params={"_fields": "name,url,authentication"}, headers={"Accept": "application/json"})
                if root_res.status_code in (301, 302, 307, 308):
                    raise ApiError(400, "Website đang chuyển hướng sang địa chỉ khác. Hãy nhập đúng địa chỉ chính thức (có hoặc không có www).")
                if root_res.status_code == 404:
                    raise ApiError(400, "Không tìm thấy WordPress REST API (/wp-json) tại website này. Kiểm tra lại địa chỉ hoặc bật Đường dẫn tĩnh trong WordPress.")
                if root_res.status_code != 200:
                    raise ApiError(502, "Không đọc được thông tin kết nối từ website WordPress này.")
                data = root_res.json()
                if not isinstance(data, dict):
                    raise ApiError(400, "Website này không trả dữ liệu WordPress REST API hợp lệ.")
                discovered = (
                    ((data.get("authentication") or {}).get("application-passwords") or {})
                    .get("endpoints", {})
                    .get("authorization")
                )
                if isinstance(discovered, str) and discovered.strip():
                    d_parts = urlsplit(discovered.strip())
                    if (
                        d_parts.scheme == "https"
                        and (d_parts.hostname or "").lower() == hostname
                        and not d_parts.username
                        and not d_parts.password
                        and d_parts.port in (None, 443)
                    ):
                        auth_endpoint = discovered.strip()
        except ApiError:
            raise
        except httpx.HTTPError:
            raise ApiError(502, "Không kết nối được tới website WordPress. Kiểm tra lại tên miền và chứng chỉ HTTPS.") from None
        except (ValueError, TypeError):
            raise ApiError(400, "Website này chưa hỗ trợ kết nối tự động WordPress REST API.") from None

        safe_return = return_hash.lstrip("#/") if isinstance(return_hash, str) else ""
        if safe_return and not _SAFE_RETURN_HASH.fullmatch(safe_return):
            safe_return = ""
        state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self.lock:
            self._generation += 1
            self._pending_site = {
                state: (
                    hashlib.sha256(nonce.encode()).digest(),
                    time.monotonic() + 600,
                    self._generation,
                    target_origin,
                    clean_origin,
                    safe_return,
                )
            }
            self._error = None
        callback_base = clean_origin + "/api/wordpress/site-callback"
        success_url = callback_base + "?" + urlencode({"state": state})
        reject_url = callback_base + "?" + urlencode({"state": state, "rejected": "1"})
        sep = "&" if "?" in auth_endpoint else "?"
        authorize_url = auth_endpoint + sep + urlencode({
            "app_name": "Folia",
            "app_id": _FOLIA_WP_APP_ID,
            "success_url": success_url,
            "reject_url": reject_url,
        })
        return authorize_url, nonce, "self_hosted"

    def complete_site_authorize(self, params, nonce):
        state = params.get("state", "")
        with self.lock:
            pending = self._pending_site.get(state)
            if not pending or not nonce or pending[1] < time.monotonic() or not secrets.compare_digest(pending[0], hashlib.sha256(nonce.encode()).digest()):
                raise ApiError(400, "Phiên xác nhận liên kết không hợp lệ hoặc đã hết hạn. Hãy thử liên kết lại.")
            del self._pending_site[state]
        _, _, expected_gen, target_origin, return_origin, return_hash = pending
        if params.get("rejected"):
            raise ApiError(400, "Bạn đã hủy xác nhận liên kết trên WordPress.")
        returned_site = params.get("site_url", "")
        if returned_site:
            if normalize_self_hosted_origin(returned_site) != target_origin:
                raise ApiError(403, "Website xác nhận không khớp với địa chỉ bạn đã chọn.")
        username = params.get("user_login", "")
        password = params.get("password", "")
        if not username or not password:
            raise ApiError(400, "WordPress không trả đủ thông tin xác thực. Hãy thử liên kết lại.")
        with self.lock:
            if expected_gen != self._generation:
                raise ApiError(409, "Phiên liên kết đã bị thay thế. Hãy thử lại.")
        self.connect_self_hosted(target_origin, username, password)
        return return_origin, return_hash

    def disconnect(self):
        with self.lock:
            self._generation += 1
            self._pending.clear()
            self._pending_return.clear()
            self._pending_site.clear()
            self._token = self._site = self._error = None
            self._delete_persisted()


def register_wordpress_routes(app, connection):
    @app.get("/api/wordpress")
    async def wordpress_status(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        return await asyncio.to_thread(connection.status)

    @app.post("/api/wordpress/connect")
    async def wordpress_connect(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        body = await parse_body(request)
        origin = request.headers.get("origin") or str(request.base_url).rstrip("/")
        url, nonce = connection.start(
            origin,
            return_hash=body.get("returnHash", "") if isinstance(body, dict) else "",
            blog=body.get("blog", "") if isinstance(body, dict) else "",
        )
        response = JSONResponse({"authorizationUrl": url})
        response.set_cookie(COOKIE, nonce, max_age=600, httponly=True, samesite="lax", secure=connection.config.redirect_uri.startswith("https:"), path="/api/wordpress")
        newsroom_id = getattr(request.state, "user", {}).get("newsroomId")
        if newsroom_id:
            response.set_cookie("folio_oauth_newsroom", newsroom_id, max_age=600, httponly=True, samesite="lax", secure=connection.config.redirect_uri.startswith("https:"), path="/api/wordpress")
        return response

    @app.post("/api/wordpress/connect-site-authorize")
    async def wordpress_connect_site_authorize(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        body = await parse_body(request)
        if not isinstance(body, dict):
            raise ApiError(400, "Dữ liệu kết nối không hợp lệ.")
        origin = request.headers.get("origin") or str(request.base_url).rstrip("/")
        url, nonce, mode = await asyncio.to_thread(
            connection.start_site_authorize,
            origin,
            body.get("siteUrl", ""),
            return_hash=body.get("returnHash", ""),
        )
        secure = origin.startswith("https:")
        response = JSONResponse({"authorizationUrl": url, "mode": mode})
        cookie_name = COOKIE if mode == "wpcom" else SITE_COOKIE
        response.set_cookie(cookie_name, nonce, max_age=600, httponly=True, samesite="lax", secure=secure, path="/api/wordpress")
        newsroom_id = getattr(request.state, "user", {}).get("newsroomId")
        if newsroom_id:
            response.set_cookie("folio_oauth_newsroom", newsroom_id, max_age=600, httponly=True, samesite="lax", secure=secure, path="/api/wordpress")
        return response

    @app.get("/api/wordpress/site-callback")
    async def wordpress_site_callback(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        params = dict(request.query_params)
        # Never record returned Application Password credentials in Uvicorn logs.
        request.scope["query_string"] = b"site_callback=redacted"
        return_origin = connection.config.origin
        return_hash = ""
        try:
            return_origin, return_hash = await asyncio.to_thread(
                connection.complete_site_authorize, params, request.cookies.get(SITE_COOKIE)
            )
        except ApiError as error:
            with connection.lock:
                connection._error = error.message
        newsroom_id = request.state.user.get("newsroomId")
        if return_hash:
            destination = "/#" + return_hash
        elif newsroom_id:
            destination = f"/#newsrooms/{newsroom_id}/wordpress"
        else:
            destination = "/#brand"
        response = RedirectResponse(return_origin + destination, status_code=303, headers={"Referrer-Policy": "no-referrer"})
        response.delete_cookie(SITE_COOKIE, path="/api/wordpress")
        response.delete_cookie("folio_oauth_newsroom", path="/api/wordpress")
        return response

    @app.post("/api/wordpress/connect-site")
    async def wordpress_connect_site(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        body = await parse_body(request)
        if not isinstance(body, dict):
            raise ApiError(400, "Dữ liệu kết nối không hợp lệ.")
        return await asyncio.to_thread(
            connection.connect_self_hosted,
            body.get("siteUrl", ""),
            body.get("username", ""),
            body.get("appPassword", ""),
        )

    @app.get("/api/wordpress/callback")
    async def wordpress_callback(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        params = dict(request.query_params)
        # Avoid recording the authorization code in Uvicorn's access log.
        request.scope["query_string"] = b"oauth_callback=redacted"
        return_hash = ""
        try:
            return_hash = await asyncio.to_thread(connection.complete, params, request.cookies.get(COOKIE))
        except ApiError as error:
            with connection.lock:
                connection._error = error.message
        newsroom_id = request.state.user.get("newsroomId")
        if return_hash:
            destination = "/#" + return_hash
        elif newsroom_id:
            destination = f"/#newsrooms/{newsroom_id}/wordpress"
        else:
            destination = "/#brand"
        response = RedirectResponse(connection.config.origin + destination, status_code=303, headers={"Referrer-Policy": "no-referrer"})
        response.delete_cookie(COOKIE, path="/api/wordpress")
        response.delete_cookie("folio_oauth_newsroom", path="/api/wordpress")
        return response

    @app.post("/api/wordpress/disconnect")
    async def wordpress_disconnect(request: Request):
        connection = getattr(request.state, "services", request.app.state).wordpress
        await asyncio.to_thread(connection.disconnect)
        response = JSONResponse(connection.status())
        response.delete_cookie(COOKIE, path="/api/wordpress")
        return response
