"""Password upgrades, persistent throttling and single-use account recovery."""
import hashlib
import hmac
import re
import secrets
import time
import unicodedata

from backend.api.errors import ApiError
from backend.security import account_email as mail

PASSWORD_ITERATIONS = 600_000
LEGACY_ITERATIONS = 260_000
MIN_PASSWORD_LENGTH = 8
WINDOW_SECONDS = 15 * 60
SCHEMA = (
    'CREATE TABLE IF NOT EXISTS auth_password_meta (username TEXT PRIMARY KEY REFERENCES users(username), iterations INTEGER NOT NULL)',
    'CREATE TABLE IF NOT EXISTS auth_throttle (bucket TEXT PRIMARY KEY, failures INTEGER NOT NULL, window_start BIGINT NOT NULL, blocked_until BIGINT NOT NULL)',
    'CREATE TABLE IF NOT EXISTS auth_recovery (code_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username), expires_at BIGINT NOT NULL)',
    'CREATE INDEX IF NOT EXISTS auth_recovery_username ON auth_recovery(username)',
    'CREATE INDEX IF NOT EXISTS auth_throttle_window ON auth_throttle(window_start)',
)


def valid_text(value):
    if not isinstance(value, str):
        return False
    try:
        value.encode('utf-8')
        return True
    except UnicodeError:
        return False


def validate_password(password):
    if not valid_text(password) or not MIN_PASSWORD_LENGTH <= len(password) <= 1000:
        raise ApiError(400, 'Mật khẩu mới cần tối thiểu 8 ký tự.')
    if not any(unicodedata.category(char) == 'Lu' for char in password):
        raise ApiError(400, 'Mật khẩu mới cần ít nhất 1 chữ in hoa.')
    if not any(unicodedata.category(char)[0] in {'P', 'S'} for char in password):
        raise ApiError(400, 'Mật khẩu mới cần ít nhất 1 ký tự đặc biệt, ví dụ @, ! hoặc $.')
    lowered = password.casefold().strip()
    if (len(set(lowered)) < 3 or re.fullmatch(r'(.{1,4})\1+', lowered)
            or lowered in {'passwordpassword', 'password12345678', '123456789012345', 'qwertyuiopasdfgh'}):
        raise ApiError(400, 'Mật khẩu quá phổ biến hoặc lặp lại. Hãy dùng một cụm từ dài khó đoán.')


class RateLimit(ApiError):
    def __init__(self, retry_after):
        super().__init__(429, 'Đã thử quá nhiều lần. Vui lòng chờ trước khi thử lại.')
        self.retry_after = max(1, retry_after)


class AccountSecurity:
    def init_security(self, db):
        for statement in SCHEMA:
            db.execute(statement)

    @staticmethod
    def _bucket(action, value):
        return action + ':' + hashlib.sha256(str(value).encode()).hexdigest()

    def _limits(self, action, username, ip):
        return [(self._bucket(action, username), 5), (self._bucket(action + '-ip', ip or 'local'), 30)]

    def _check_limits(self, limits):
        now = int(time.time())
        with self.store.connect() as db:
            for bucket, _ in limits:
                row = db.execute('SELECT blocked_until FROM auth_throttle WHERE bucket=?', (bucket,)).fetchone()
                if row and row[0] > now:
                    raise RateLimit(row[0] - now)

    def _fail(self, limits):
        now = int(time.time())
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM auth_throttle WHERE window_start<? AND blocked_until<=?', (now - 86400, now))
            for bucket, maximum in limits:
                row = db.execute('SELECT failures, window_start, blocked_until FROM auth_throttle WHERE bucket=?', (bucket,)).fetchone()
                count, start, blocked = row if row and row[1] + WINDOW_SECONDS > now else (0, now, 0)
                count += 1
                if count >= maximum:
                    blocked = max(blocked, start + WINDOW_SECONDS)
                db.execute('INSERT INTO auth_throttle VALUES (?, ?, ?, ?) ON CONFLICT (bucket) DO UPDATE SET failures=excluded.failures, window_start=excluded.window_start, blocked_until=excluded.blocked_until',
                           (bucket, count, start, blocked))

    def limit_public(self, action, ip, maximum=30):
        limits = [(self._bucket(action, ip or 'local'), maximum)]
        self._check_limits(limits)
        self._fail(limits)

    @staticmethod
    def _meta(db, username, iterations=PASSWORD_ITERATIONS):
        db.execute('INSERT INTO auth_password_meta VALUES (?, ?) ON CONFLICT (username) DO UPDATE SET iterations=excluded.iterations', (username, iterations))

    def _credentials(self, db, username):
        return db.execute("SELECT u.salt, u.password_hash, u.role, m.iterations FROM users u LEFT JOIN auth_password_meta m ON m.username=u.username WHERE u.username=? AND u.role!='retired'", (username,)).fetchone()

    def _matches(self, password, row):
        if not row:
            self._hash(password, b'folio-dummy-salt', PASSWORD_ITERATIONS)
            return False
        iterations = row[3] or LEGACY_ITERATIONS
        if hmac.compare_digest(self._hash(password, bytes(row[0]), iterations), bytes(row[1])):
            return True
        # Compatibility for pre-metadata imports made with the current hash function.
        return row[3] is None and hmac.compare_digest(self._hash(password, bytes(row[0]), PASSWORD_ITERATIONS), bytes(row[1]))

    def _upgrade(self, db, username, password, row):
        if row[3] != PASSWORD_ITERATIONS:
            salt = secrets.token_bytes(16)
            db.execute('UPDATE users SET salt=?, password_hash=? WHERE username=?', (salt, self._hash(password, salt), username))
            self._meta(db, username)

    def check_password(self, username, password, ip=None):
        if not valid_text(password) or not 1 <= len(password) <= 1000:
            raise ApiError(400, 'Cần nhập mật khẩu hợp lệ.')
        limits = self._limits('verify', username, ip)
        self._check_limits(limits)
        with self.store.connect() as db:
            row = self._credentials(db, username)
        if not self._matches(password, row):
            self._fail(limits)
            raise ApiError(403, 'Mật khẩu không đúng.')
        with self.store.connect() as db:
            db.execute('DELETE FROM auth_throttle WHERE bucket=?', (limits[0][0],))

    def password_login(self, username, password, ip=None):
        if not valid_text(username) or not valid_text(password) or len(username) > 254 or len(password) > 1000:
            raise ApiError(400, 'Thông tin đăng nhập không hợp lệ.')
        identifier = username.strip().removeprefix('@')
        with self.store.connect() as db:
            canonical = mail.find_email(db, identifier.lower()) if '@' in identifier else mail.find_handle(db, identifier)
        username = canonical or identifier.casefold()
        limits = self._limits('login', username, ip)
        self._check_limits(limits)
        with self.store.connect() as db:
            row = self._credentials(db, username)
        if not self._matches(password, row):
            self._fail(limits)
            raise ApiError(401, 'Sai tài khoản hoặc mật khẩu.')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            current = self._credentials(db, username)
            if not current or (bytes(current[1]) != bytes(row[1]) and not self._matches(password, current)):
                raise ApiError(401, 'Thông tin đăng nhập đã thay đổi. Hãy thử lại.')
            self._upgrade(db, username, password, current)
            db.execute('DELETE FROM auth_throttle WHERE bucket=?', (limits[0][0],))
            token = self._new_session(db, username)
            profile = self.profile(db, username, current[2])
        return token, profile

    def _new_session(self, db, username):
        from backend.security.auth import SESSION_SECONDS
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        db.execute('DELETE FROM sessions WHERE expires_at<=?', (now,))
        db.execute('INSERT INTO sessions VALUES (?, ?, ?)', (self._token_hash(token), username, now + SESSION_SECONDS))
        return token

    @staticmethod
    def _code_hash(code):
        return hashlib.sha256(code.replace('-', '').replace(' ', '').upper().encode()).hexdigest()

    def _recovery_codes(self, db, username, count=5, expires_at=0):
        db.execute('DELETE FROM auth_recovery WHERE username=?', (username,))
        codes = []
        for _ in range(count):
            value = secrets.token_hex(16).upper()
            code = '-'.join(value[i:i+4] for i in range(0, len(value), 4))
            db.execute('INSERT INTO auth_recovery VALUES (?, ?, ?)', (self._code_hash(code), username, expires_at))
            codes.append(code)
        return codes

    def change_password(self, username, current_password, new_password, ip=None):
        validate_password(new_password)
        self.check_password(username, current_password, ip)
        if current_password == new_password:
            raise ApiError(400, 'Mật khẩu mới cần khác mật khẩu hiện tại.')
        salt = secrets.token_bytes(16)
        password_hash = self._hash(new_password, salt)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not self._matches(current_password, self._credentials(db, username)):
                raise ApiError(409, 'Mật khẩu đã đổi trong lúc xử lý. Hãy đăng nhập lại.')
            db.execute('UPDATE users SET salt=?,password_hash=? WHERE username=?', (salt, password_hash, username))
            self._meta(db, username)
            db.execute('DELETE FROM sessions WHERE username=?', (username,))
            token = self._new_session(db, username)
        return token

    def recovery_codes(self, username, password, ip=None):
        self.check_password(username, password, ip)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not self._matches(password, self._credentials(db, username)):
                raise ApiError(409, 'Mật khẩu đã đổi. Hãy đăng nhập lại.')
            return self._recovery_codes(db, username)

    def reset_password(self, username, code, new_password, ip=None):
        if not valid_text(username) or len(username) > 254 or not valid_text(code) or len(code) > 200:
            raise ApiError(400, 'Thông tin khôi phục không hợp lệ.')
        limits = self._limits('reset', username, ip)
        self._check_limits(limits)
        self._fail(limits)
        validate_password(new_password)
        salt = secrets.token_bytes(16)
        password_hash = self._hash(new_password, salt)
        now = int(time.time())
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT r.username FROM auth_recovery r JOIN users u ON r.username=u.username WHERE r.code_hash=? AND r.username=? AND (r.expires_at=0 OR r.expires_at>?) AND u.role!='retired'", (self._code_hash(code), username, now)).fetchone()
            if not row:
                raise ApiError(400, 'Tài khoản hoặc mã khôi phục không hợp lệ, đã dùng hoặc đã hết hạn.')
            db.execute('UPDATE users SET salt=?,password_hash=? WHERE username=?', (salt, password_hash, username))
            self._meta(db, username)
            db.execute('DELETE FROM sessions WHERE username=?', (username,))
            db.execute('DELETE FROM auth_throttle WHERE bucket=?', (self._bucket('login', username),))
            codes = self._recovery_codes(db, username)
        return {'ok': True, 'recoveryCodes': codes}

    def admin_recovery(self, admin_username, password, username, ip=None):
        self.check_password(admin_username, password, ip)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            admin = self._credentials(db, admin_username)
            target = self._credentials(db, username)
            if not admin or admin[2] != 'admin' or not self._matches(password, admin):
                raise ApiError(403, 'Chỉ quản trị viên được cấp mã khôi phục.')
            if not target or target[2] == 'admin':
                raise ApiError(403, 'Dùng mã dự phòng cá nhân để khôi phục tài khoản quản trị.')
            return self._recovery_codes(db, username, count=1, expires_at=int(time.time()) + 15 * 60)[0]
