"""Local role accounts and revocable SQLite-backed browser sessions."""

import hashlib
import hmac
import json
import secrets
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from .api.errors import ApiError

COOKIE = "folio_session"
SESSION_SECONDS = 12 * 60 * 60
DEMO_ACCOUNTS = {"user": "writer", "writer": "writer", "reviewer": "reviewer", "admin": "admin"}


def authorize(user, path, method):
    """Deny ungranted mutations even when called outside the frontend."""
    role = user["role"]
    if role not in {"writer", "reviewer", "admin"}:
        raise ApiError(403, "Vai trò không được hỗ trợ.")
    if path == "admin/users" and role != "admin":
        raise ApiError(403, "Chỉ quản trị viên được xem tài khoản.")
    if path == "wordpress/callback" and role != "admin":
        raise ApiError(403, "Chỉ quản trị viên được kết nối WordPress.")
    if method == "GET" or path == "auth/logout":
        return
    allowed = False
    if path.startswith('brand-profiles') and method == 'POST':
        allowed = role == 'admin'
    elif path == 'brand/schema-profile' and method == 'PUT':
        allowed = role == 'admin'
    elif path.startswith('publication-jobs/') and method == 'POST':
        action = path.rsplit('/', 1)[-1]
        allowed = (action in {'confirm', 'cancel', 'reconcile'} and role == 'reviewer') or (action == 'execute' and role in {'writer', 'reviewer'})
    elif path in {'b04/inputs', 'b04/runs'} and method == 'POST':
        allowed = role in {'writer', 'admin'}
    elif path == "articles" and method == "POST":
        allowed = role == "writer"
    elif path.startswith("articles/") and method == "POST":
        action = path.rsplit("/", 1)[-1]
        allowed = (action in {"approve", "reject", 'decide'} and role == "reviewer") or (action in {"run", "edit", "recheck", 'editor', 'validate', 'structure', 'schema', 'submit', 'withdraw', 'publication'} and role == "writer")
    elif path == "brand" and method == "PUT":
        allowed = role == "admin"
    elif path in {"research/search", "research/fetch"} and method == "POST":
        allowed = role in {"writer", "admin"}
    elif path == "visibility" and method == "POST":
        allowed = role in {"writer", "reviewer"}
    elif path in {"ai/test", "wordpress/connect", "wordpress/disconnect"} and method == "POST":
        allowed = role == "admin"
    if not allowed:
        raise ApiError(403, "Tài khoản không có quyền thực hiện thao tác này.")


class Auth:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            for username, role in DEMO_ACCOUNTS.items():
                if not db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                    salt = secrets.token_bytes(16)
                    digest = self._hash("123", salt)
                    db.execute("INSERT INTO users VALUES (?, ?, ?, ?) ON CONFLICT (username) DO NOTHING", (username, salt, digest, role))

    def users(self):
        with self.store.connect() as db:
            rows = db.execute("SELECT username, role FROM users ORDER BY username").fetchall()
        return [{"username": row[0], "role": row[1]} for row in rows]

    @staticmethod
    def _hash(password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 260_000)

    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode()).digest()

    def login(self, username, password):
        if not isinstance(username, str) or not isinstance(password, str) or len(username) > 100 or len(password) > 1000:
            raise ApiError(400, "Thông tin đăng nhập không hợp lệ.")
        with self.store.connect() as db:
            row = db.execute("SELECT salt, password_hash, role FROM users WHERE username=?", (username,)).fetchone()
            valid = row is not None and hmac.compare_digest(self._hash(password, row[0]), row[1])
            if not valid:
                raise ApiError(401, "Sai tài khoản hoặc mật khẩu.")
            token = secrets.token_urlsafe(32)
            now = int(time.time())
            db.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (self._token_hash(token), username, now + SESSION_SECONDS))
        return token, {"username": username, "role": row[2]}

    def user(self, token):
        if not token:
            return None
        with self.store.connect() as db:
            row = db.execute("SELECT users.username, users.role FROM sessions JOIN users USING (username) WHERE token_hash=? AND expires_at>?", (self._token_hash(token), int(time.time()))).fetchone()
        return {"username": row[0], "role": row[1]} if row else None

    def logout(self, token):
        if token:
            with self.store.connect() as db:
                db.execute("DELETE FROM sessions WHERE token_hash=?", (self._token_hash(token),))


def register_auth_routes(app, auth):
    @app.post("/api/auth/login")
    async def login(request: Request):
        parts = []
        size = 0
        async for part in request.stream():
            size += len(part)
            if size > 4096:
                raise ApiError(413, "Nội dung yêu cầu quá lớn.")
            parts.append(part)
        try:
            body = json.loads(b"".join(parts) or b"{}")
        except (ValueError, UnicodeError):
            raise ApiError(400, "Dữ liệu JSON không hợp lệ.") from None
        if not isinstance(body, dict):
            raise ApiError(400, "Đầu vào phải là JSON object.")
        token, user = auth.login(body.get("username"), body.get("password"))
        response = JSONResponse(user)
        response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="lax", secure=request.url.scheme == "https", path="/api")
        return response

    @app.get("/api/auth/me")
    async def me(request: Request):
        user = auth.user(request.cookies.get(COOKIE))
        if not user:
            raise ApiError(401, "Vui lòng đăng nhập.")
        return user

    @app.post("/api/auth/logout")
    async def logout(request: Request):
        auth.logout(request.cookies.get(COOKIE))
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE, path="/api")
        return response
