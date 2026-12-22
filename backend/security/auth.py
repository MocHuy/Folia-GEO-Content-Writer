"""Local role accounts and revocable SQLite-backed browser sessions."""

import asyncio
import hashlib
import hmac
import json
import re
import secrets
import time

from fastapi import Request
from fastapi.responses import JSONResponse

from backend.api.errors import ApiError, text
from backend.security import account_email as mail
from backend.security.account_security import AccountSecurity, PASSWORD_ITERATIONS, validate_password

COOKIE = "folio_session"
SESSION_SECONDS = 12 * 60 * 60
PASSWORD_PROOF_SECONDS = 900
DEFAULT_ACCOUNTS = {"admin": "admin", "user": "writer", "user2": "reviewer"}
LEGACY_ACCOUNTS = {"writer": "user", "reviewer": "user2"}


def account_matches(user, username):
    return bool(username) and username in (user["username"], user.get("previousUsername"))


def can_publish_wordpress(user):
    if not user:
        return False
    role = user.get('newsroomRole') or user.get('role')
    return role == 'owner' or (role == 'reviewer' and
                              (not user.get('newsroomId') or user.get('canPublish') is True))


def require_wordpress_publisher(user):
    if not can_publish_wordpress(user):
        raise ApiError(403, 'Chỉ reviewer hoặc chủ tòa soạn có quyền xuất bản mới được gửi bài lên WordPress.')


def require_article_delete_owner(user):
    if (not user or not user.get('newsroomId') or user.get('newsroomRole') != 'owner'
            or user.get('newsroomOwner') != user['username']):
        raise ApiError(403, 'Chỉ chủ tòa soạn được xóa bài viết.')


def authorize(user, path, method):
    """Deny ungranted mutations even when called outside the frontend."""
    role = user["role"]
    if path.startswith("admin/"):
        if role != "admin":
            raise ApiError(403, "Chỉ quản trị viên được truy cập khu quản trị.")
        return
    if path == "newsrooms" or path.startswith("newsrooms/"):
        return
    if path in {"auth/logout", "auth/change-password", "auth/recovery-codes", "auth/account", "auth/account/password/verify", "auth/account/password/otp", "auth/account/password", "mascot-banter"}:
        return
    if path == 'research/policy':
        if method == 'GET' or (method == 'PUT' and user.get('newsroomId') and user.get('newsroomRole', role) in {'owner', 'editor_in_chief'}):
            return
        raise ApiError(403, 'Chỉ chủ tòa soạn và biên tập trưởng được sửa nguồn.')
    if path.startswith('research/discovery') or path.startswith('research/manage/') or path == 'research/ingest':
        if not user.get('newsroomId'):
            raise ApiError(400, 'Chọn tòa soạn trước khi quản lý nguồn.')
        if path.endswith('/decide') or path.endswith('/domain'):
            allowed = user.get('newsroomRole', role) in {'owner', 'editor_in_chief'}
        else:
            allowed = method == 'GET' or path in {'research/manage/list', 'research/manage/stats', 'research/manage/detail', 'research/manage/impact'} or role in {'owner', 'writer', 'admin'} or user.get('newsroomRole') == 'editor_in_chief'
        if not allowed:
            raise ApiError(403, 'Bạn không có quyền quản lý nguồn.')
        return
    if path.split('/', 1)[0] in {'content-calendars', 'brand-memory'}:
        if not user.get('newsroomId'):
            raise ApiError(400, 'Chọn tòa soạn trước khi dùng lịch nội dung.')
        allowed_roles = {'owner', 'writer'} if path.startswith('content-calendars') else {'owner', 'reviewer'}
        if method != 'GET' and role not in allowed_roles:
            raise ApiError(403, 'Tài khoản không có quyền thực hiện thao tác này.')
        return
    if path.startswith("visibility/"):
        if not user.get("newsroomId"):
            raise ApiError(400, "Chọn tòa soạn trước khi đo độ hiện diện.")
        if method != "GET" and role not in {"owner", "writer"}:
            raise ApiError(403, "Tài khoản không có quyền bắt đầu hoặc tiếp tục lần đo.")
        return
    if method == 'DELETE' and re.fullmatch(r'articles/[^/]+', path):
        require_article_delete_owner(user)
        return
    if path.startswith('publication-jobs/') and method == 'POST':
        require_wordpress_publisher(user)
        return
    if role == "owner":
        return
    if role not in {"writer", "reviewer", "admin"}:
        raise ApiError(403, "Vai trò không được hỗ trợ.")
    if path in {"wordpress/callback", "wordpress/site-callback"} and role != "admin":
        raise ApiError(403, "Chỉ quản trị viên được kết nối WordPress.")
    if method == "GET" or path == "auth/logout":
        return
    allowed = False
    if path.startswith('brand-profiles') and method == 'POST':
        allowed = role == 'admin'
    elif path == 'brand/schema-profile' and method == 'PUT':
        allowed = role == 'admin'
    elif path in {'b04/inputs', 'b04/runs'} and method == 'POST':
        allowed = role in {'writer', 'admin'}
    elif path.startswith('b04/sets/') and method in {'PATCH', 'DELETE'}:
        allowed = role in {'writer', 'admin'}
    elif path == "articles" and method == "POST":
        allowed = role == "writer"
    elif path.startswith("articles/") and method == "POST":
        action = path.rsplit("/", 1)[-1]
        if action == "passage-note" and role in {"writer", "reviewer"} and user.get("newsroomId"):
            return
        if action == 'publication' and can_publish_wordpress(user):
            return
        allowed = (action in {"approve", "reject", "refresh-approve", "refresh-reject", 'decide'} and role == "reviewer") or (action in {"claim-preview", "claim-save", "run", "edit", "revise", "recheck", "refresh", "refresh-restore", "archive", "unarchive", "schedule", 'editor', 'validate', 'structure', 'schema', 'submit', 'withdraw', 'publication'} and role == "writer") or (action in {"schema", "publication"} and user.get("canPublish"))
    elif path == "brand" and method == "PUT":
        allowed = role == "admin"
    elif path.startswith('sources/') and method == 'DELETE':
        allowed = role in {'writer', 'admin'}
    elif path in {"research/search", "research/fetch", "research/website", "research/answers", "research/query-and-answer"} and method == "POST":
        allowed = role in {"writer", "admin"}
    elif path in {"ai/test", "wordpress/connect", "wordpress/connect-site", "wordpress/connect-site-authorize", "wordpress/disconnect"} and method == "POST":
        allowed = role == "admin"
    if not allowed:
        raise ApiError(403, "Tài khoản không có quyền thực hiện thao tác này.")


class Auth(AccountSecurity):
    def __init__(self, store, *, seed_default_accounts=True):
        self.store = store
        self.send_mail = mail.gmail_sender({})
        self.public_url = "http://localhost:5174"
        with store.connect() as db:
            mail.initialize_accounts(db)
            self.init_security(db)
            for username, role in (DEFAULT_ACCOUNTS.items() if seed_default_accounts else ()):
                if not db.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
                    salt = secrets.token_bytes(16)
                    digest = self._hash("123", salt)
                    db.execute("INSERT INTO users VALUES (?, ?, ?, ?) ON CONFLICT (username) DO NOTHING", (username, salt, digest, role))
                    self._meta(db, username)

    def retire_legacy_defaults(self):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for previous, current in LEGACY_ACCOUNTS.items():
                row = db.execute("SELECT salt, password_hash, role FROM users WHERE username=?", (previous,)).fetchone()
                if not row or row[2] != DEFAULT_ACCOUNTS[current] or not self._matches("123", self._credentials(db, previous)):
                    continue
                replacement = db.execute("SELECT role FROM users WHERE username=?", (current,)).fetchone()
                if not replacement or replacement[0] == "member":
                    continue
                db.execute("UPDATE newsrooms SET owner=? WHERE owner=?", (current, previous))
                db.execute(
                    """INSERT INTO newsroom_members (newsroom_id, username, role, can_publish)
                       SELECT newsroom_id, ?, role, can_publish FROM newsroom_members WHERE username=?
                       ON CONFLICT (newsroom_id, username) DO UPDATE SET
                         role=CASE WHEN excluded.role='owner' THEN 'owner' ELSE newsroom_members.role END,
                         can_publish=CASE WHEN excluded.can_publish=1 THEN 1 ELSE newsroom_members.can_publish END""",
                    (current, previous),
                )
                db.execute("DELETE FROM newsroom_members WHERE username=?", (previous,))
                db.execute("DELETE FROM sessions WHERE username=?", (previous,))
                db.execute("UPDATE users SET role='retired' WHERE username=?", (previous,))

    def request_user(self, user):
        username = user["username"]
        previous = next((name for name, current in LEGACY_ACCOUNTS.items() if current == username), None)
        if previous:
            with self.store.connect() as db:
                if db.execute("SELECT 1 FROM users WHERE username=? AND role='retired'", (previous,)).fetchone():
                    return {**user, "previousUsername": previous}
        return user

    def users(self):
        with self.store.connect() as db:
            rows = db.execute("SELECT username, role FROM users WHERE role!='retired' ORDER BY username").fetchall()
        return [{"username": row[0], "role": row[1]} for row in rows]

    def revoke_user_sessions(self, username):
        with self.store.connect() as db:
            account = db.execute("SELECT role FROM users WHERE username=? AND role!='retired'", (username,)).fetchone()
            if not account:
                raise ApiError(404, "Không tìm thấy tài khoản.")
            if account[0] == "admin":
                raise ApiError(403, "Phiên quản trị viên chỉ được kết thúc bằng thao tác đăng xuất.")
            return db.execute("DELETE FROM sessions WHERE username=?", (username,)).rowcount

    @staticmethod
    def _hash(password, salt, iterations=PASSWORD_ITERATIONS):
        return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)

    @staticmethod
    def _token_hash(token):
        return hashlib.sha256(token.encode()).digest()

    def verify_password(self, username, password):
        return self.check_password(username, password)

    def login(self, username, password, ip=None):
        return self.password_login(username, password, ip)

    @staticmethod
    def profile(db, username, role):
        row = db.execute("""SELECT a.handle, COALESCE(a.display_name, p.display_name)
            FROM users u LEFT JOIN account_settings a ON a.username=u.username
            LEFT JOIN account_profiles p ON p.username=u.username WHERE u.username=?""", (username,)).fetchone()
        user = {"username": username, "role": role}
        if row and row[0]:
            user["accountCode"] = row[0]
        if row and row[1]:
            user["displayName"] = row[1]
        return user

    def _signed_in(self, db, token):
        row = db.execute("""SELECT u.username, u.role, p.email, u.salt, u.password_hash
            FROM sessions s JOIN users u ON u.username=s.username
            LEFT JOIN account_profiles p ON p.username=u.username
            WHERE s.token_hash=? AND s.expires_at>? AND u.role!='retired'""",
            (self._token_hash(token or ""), int(time.time()))).fetchone()
        if not row:
            raise ApiError(401, "Vui lòng đăng nhập.")
        return row

    def account_details(self, token):
        with self.store.connect() as db:
            username, role, email, _, _ = self._signed_in(db, token)
            return {"user": self.profile(db, username, role), "verifiedEmail": email}

    def update_account(self, token, body):
        name = " ".join(text(body.get("displayName"), "Tên hiển thị", 1, 80).split())
        handle = text(body.get("accountCode"), "Mã tài khoản", 1, 100)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            username, role, _, salt, password_hash = self._signed_in(db, token)
            current = self.profile(db, username, role)
            if handle != current.get("accountCode", username):
                if not mail.HANDLE.fullmatch(handle):
                    raise ApiError(400, mail.HANDLE_RULES)
                password = body.get("currentPassword")
                if not isinstance(password, str) or not 1 <= len(password) <= 1000:
                    raise ApiError(400, "Nhập mật khẩu hiện tại để đổi mã tài khoản.")
                if not self._matches(password, self._credentials(db, username)):
                    raise ApiError(403, "Mật khẩu hiện tại không đúng.")
                if mail.handle_in_use(db, handle, except_username=username):
                    raise ApiError(409, "Mã tài khoản đã được sử dụng.")
            db.execute("""INSERT INTO account_settings (username, handle, display_name) VALUES (?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET handle=excluded.handle, display_name=excluded.display_name""",
                (username, handle if handle != username else None, name))
            return self.profile(db, username, role)

    def _password_proof(self, token, username, password_hash, expiry):
        message = f"password-change:{username}:{expiry}:{password_hash.hex()}".encode()
        signature = hmac.new(self._token_hash(token), message, hashlib.sha256).hexdigest()
        return f"{expiry}.{signature}"

    def _check_password_proof(self, token, username, password_hash, proof):
        match = isinstance(proof, str) and re.fullmatch(r"([0-9]{1,12})\.[a-f0-9]{64}", proof)
        if not match or int(match[1]) <= time.time() or not hmac.compare_digest(
                proof, self._password_proof(token, username, password_hash, int(match[1]))):
            raise ApiError(403, "Hãy xác nhận lại mật khẩu hiện tại.")

    def confirm_password_change(self, token, password):
        if not isinstance(password, str) or not 1 <= len(password) <= 1000:
            raise ApiError(400, "Nhập mật khẩu hiện tại.")
        now = int(time.time())
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            username, _, email, salt, password_hash = self._signed_in(db, token)
            if not email:
                raise ApiError(409, "Tài khoản chưa có email đã xác minh để nhận OTP.")
            db.execute("DELETE FROM password_change_attempts WHERE window_start<=?", (now - 600,))
            attempts = db.execute("SELECT attempts FROM password_change_attempts WHERE username=?", (username,)).fetchone()
            if attempts and attempts[0] >= 5:
                raise ApiError(429, "Đã hết lượt kiểm tra mật khẩu. Hãy thử lại sau 10 phút.")
            if self._matches(password, self._credentials(db, username)):
                db.execute("DELETE FROM password_change_attempts WHERE username=?", (username,))
                return {"proof": self._password_proof(token, username, password_hash, now + PASSWORD_PROOF_SECONDS)}
            db.execute("""INSERT INTO password_change_attempts VALUES (?, ?, 1)
                ON CONFLICT(username) DO UPDATE SET attempts=password_change_attempts.attempts+1""", (username, now))
        raise ApiError(403, "Mật khẩu hiện tại không đúng.")

    def issue_password_code(self, token, proof):
        now = int(time.time())
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(16)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            username, _, email, _, password_hash = self._signed_in(db, token)
            if not email:
                raise ApiError(409, "Tài khoản chưa có email đã xác minh để nhận OTP.")
            self._check_password_proof(token, username, password_hash, proof)
            db.execute("DELETE FROM password_change_codes WHERE sent_at<=?", (now - mail.OTP_SECONDS,))
            issued = db.execute("""INSERT INTO password_change_codes VALUES (?, ?, ?, ?, 0)
                ON CONFLICT(username) DO UPDATE SET salt=excluded.salt, digest=excluded.digest,
                sent_at=excluded.sent_at, attempts=0 WHERE password_change_codes.sent_at<=? RETURNING username""",
                (username, salt, mail.otp_hash(code, salt), now, now - 60)).fetchone()
            if not issued:
                raise ApiError(429, "Vui lòng chờ 60 giây trước khi yêu cầu mã mới.")
        try:
            self.send_mail(email, "Mã đổi mật khẩu Folia",
                           f"Mã đổi mật khẩu của bạn là {code}. Mã có hiệu lực trong 10 phút.\n"
                           "Nếu bạn không yêu cầu, hãy bỏ qua thư này.")
        except Exception:
            with self.store.connect() as db:
                db.execute("DELETE FROM password_change_codes WHERE username=? AND salt=?", (username, salt))
            raise
        return {"sent": True}

    def change_password_with_otp(self, token, body):
        password = body.get("password")
        code = text(body.get("otp"), "Mã OTP", 6, 6)
        validate_password(password)
        if not re.fullmatch(r"[0-9]{6}", code):
            raise ApiError(400, "Mã OTP gồm 6 chữ số.")
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            username, _, email, _, password_hash = self._signed_in(db, token)
            self._check_password_proof(token, username, password_hash, body.get("proof"))
            row = db.execute("SELECT salt,digest,sent_at,attempts FROM password_change_codes WHERE username=?",
                             (username,)).fetchone()
            if not email or not row or row[2] + mail.OTP_SECONDS <= time.time() or row[3] >= 5:
                raise ApiError(400, "Mã đã hết hạn hoặc hết lượt thử. Hãy yêu cầu mã mới.")
            if hmac.compare_digest(mail.otp_hash(code, row[0]), row[1]):
                salt = secrets.token_bytes(16)
                db.execute("UPDATE users SET salt=?,password_hash=? WHERE username=?",
                           (salt, self._hash(password, salt), username))
                self._meta(db, username)
                db.execute("DELETE FROM password_change_codes WHERE username=?", (username,))
                db.execute("DELETE FROM sessions WHERE username=? AND token_hash<>?",
                           (username, self._token_hash(token)))
                return {"ok": True}
            db.execute("UPDATE password_change_codes SET attempts=attempts+1 WHERE username=?", (username,))
        raise ApiError(400, "Mã OTP chưa đúng. Hãy kiểm tra lại email.")

    def register(self, username, password, *, registration=None):
        if not isinstance(username, str) or not mail.HANDLE.fullmatch(username):
            raise ApiError(400, mail.HANDLE_RULES)
        validate_password(password)
        if registration is not None:
            address = mail.email_address(registration.get("email"))
            display_name = text(registration.get("displayName"), "Tên hiển thị", 1, 80)
            code = text(registration.get("otp"), "Mã OTP", 6, 6)
        salt = secrets.token_bytes(16)
        digest = self._hash(password, salt)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if mail.handle_in_use(db, username):
                raise ApiError(409, "Mã tài khoản đã được sử dụng.")
            if registration is not None:
                if mail.find_email(db, address):
                    raise ApiError(409, "Email đã được sử dụng.")
                if registration.get("invitation"):
                    invitation = mail.preview_invitation(db, registration["invitation"])
                    if invitation["email"] != address:
                        raise ApiError(403, "Hãy dùng đúng email được mời.")
            if registration is None or mail.verify_code(db, address, code):
                db.execute("INSERT INTO users (username, salt, password_hash, role) VALUES (?, ?, ?, ?)",
                           (username, salt, digest, "member"))
                if registration is not None:
                    db.execute("INSERT INTO account_profiles VALUES (?, ?, ?)", (username, address, display_name))
                    mail.attach_invitations(db, address, username)
                self._meta(db, username)
                return {"username": username, "recoveryCodes": self._recovery_codes(db, username)}
        # Commit the failed attempt before returning the error.
        raise ApiError(400, "Mã OTP chưa đúng. Hãy kiểm tra lại email.")

    def user(self, token):
        if not token:
            return None
        with self.store.connect() as db:
            row = db.execute(
                """SELECT u.username, u.role, a.handle, COALESCE(a.display_name, p.display_name)
                   FROM sessions s
                   JOIN users u ON u.username=s.username
                   LEFT JOIN account_settings a ON a.username=u.username
                   LEFT JOIN account_profiles p ON p.username=u.username
                   WHERE s.token_hash=? AND s.expires_at>? AND u.role!='retired'""",
                (self._token_hash(token), int(time.time())),
            ).fetchone()
        if not row:
            return None
        user = {"username": row[0], "role": row[1]}
        if row[2]:
            user["accountCode"] = row[2]
        if row[3]:
            user["displayName"] = row[3]
        return user

    def logout(self, token):
        if token:
            with self.store.connect() as db:
                db.execute("DELETE FROM sessions WHERE token_hash=?", (self._token_hash(token),))


def register_auth_routes(app, auth):
    from backend.api.routers.dependencies import parse_body

    def client_ip(request):
        return request.client.host if request.client else 'local'

    def cookie_response(request, data, token):
        response = JSONResponse(data)
        response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite='lax',
                            secure=app.state.web_security.secure_cookie(request), path='/api')
        return response

    @app.post("/api/auth/register", status_code=201)
    async def register(request: Request):
        body = await parse_body(request, max_size=4096)
        await asyncio.to_thread(auth.limit_public, 'register', request.client.host if request.client else 'local')
        return await asyncio.to_thread(auth.register, body.get("username"), body.get("password"), registration=body)

    @app.post("/api/auth/otp")
    async def otp(request: Request):
        body = await parse_body(request, max_size=4096)
        await asyncio.to_thread(auth.limit_public, 'otp', request.client.host if request.client else 'local')
        return await asyncio.to_thread(mail.issue_code, auth, body.get("email"))

    @app.post("/api/auth/check")
    async def check(request: Request):
        body = await parse_body(request, max_size=4096)
        with auth.store.connect() as db:
            if "email" in body:
                return {"available": not mail.find_email(db, mail.email_address(body["email"]))}
            handle = text(body.get("username"), "Tên tài khoản", 1, 100)
            if mail.find_handle(db, handle):
                return {"available": False}
            if not mail.HANDLE.fullmatch(handle):
                raise ApiError(400, mail.HANDLE_RULES)
            if body.get("purpose") == "invite":
                return {"available": not mail.find_handle(db, handle)}
            return {"available": not mail.handle_in_use(db, handle)}

    @app.post("/api/auth/invitation")
    async def invitation(request: Request):
        body = await parse_body(request, max_size=4096)
        with auth.store.connect() as db:
            return mail.preview_invitation(db, body.get("token"))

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
        token, user = await asyncio.to_thread(auth.login, body.get("username"), body.get("password"), client_ip(request))
        return cookie_response(request, user, token)

    @app.post('/api/auth/change-password')
    async def change_password(request: Request):
        from backend.api.routers.dependencies import parse_body
        body = await parse_body(request, max_size=8192)
        user = auth.user(request.cookies.get(COOKIE))
        if not user:
            raise ApiError(401, 'Vui lòng đăng nhập.')
        token = await asyncio.to_thread(auth.change_password, user['username'], body.get('currentPassword'), body.get('newPassword'), client_ip(request))
        return cookie_response(request, {'ok': True}, token)

    @app.post('/api/auth/recovery-codes')
    async def recovery_codes(request: Request):
        from backend.api.routers.dependencies import parse_body
        body = await parse_body(request, max_size=4096)
        user = auth.user(request.cookies.get(COOKIE))
        if not user:
            raise ApiError(401, 'Vui lòng đăng nhập.')
        return {'recoveryCodes': await asyncio.to_thread(auth.recovery_codes, user['username'], body.get('password'), client_ip(request))}

    @app.post('/api/auth/reset-password')
    async def reset_password(request: Request):
        from backend.api.routers.dependencies import parse_body
        body = await parse_body(request, max_size=8192)
        result = await asyncio.to_thread(auth.reset_password, body.get('username'), body.get('recoveryCode'), body.get('newPassword'), client_ip(request))
        response = JSONResponse(result)
        response.delete_cookie(COOKIE, path='/api')
        return response

    @app.get("/api/auth/me")
    async def me(request: Request):
        user = auth.user(request.cookies.get(COOKIE))
        if not user:
            raise ApiError(401, "Vui lòng đăng nhập.")
        return user

    @app.get("/api/auth/account")
    async def get_account(request: Request):
        return await asyncio.to_thread(auth.account_details, request.cookies.get(COOKIE))

    @app.patch("/api/auth/account")
    async def update_account(request: Request):
        body = await parse_body(request, max_size=8192)
        return await asyncio.to_thread(auth.update_account, request.cookies.get(COOKIE), body)

    @app.post("/api/auth/account/password/verify")
    async def verify_old_password(request: Request):
        body = await parse_body(request, max_size=8192)
        return await asyncio.to_thread(auth.confirm_password_change, request.cookies.get(COOKIE), body.get("currentPassword"))

    @app.post("/api/auth/account/password/otp")
    async def send_password_code(request: Request):
        body = await parse_body(request, max_size=1024)
        return await asyncio.to_thread(auth.issue_password_code, request.cookies.get(COOKIE), body.get("proof"))

    @app.post("/api/auth/account/password")
    async def update_password(request: Request):
        body = await parse_body(request, max_size=8192)
        return await asyncio.to_thread(auth.change_password_with_otp, request.cookies.get(COOKIE), body)

    @app.post("/api/auth/logout")
    async def logout(request: Request):
        auth.logout(request.cookies.get(COOKIE))
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE, path="/api")
        return response
