"""Verified email identities and invitations for people who have not registered."""
import hashlib
import hmac
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from uuid import uuid4

from backend.api.errors import ApiError, text

HANDLE = re.compile(r"(?=.{1,30}\Z)(?!\.)(?!.*\.\.)(?!.*\.$)[a-zA-Z0-9._]+")
HANDLE_RULES = ("Tên tài khoản cần từ 1 đến 30 ký tự, chỉ gồm a-z, A-Z, 0-9, . và _. "
                "Không có khoảng trắng hoặc dấu tiếng Việt; không bắt đầu/kết thúc bằng . "
                "và không có hai dấu . liên tiếp. Tên không phân biệt chữ hoa/thường "
                "và phải chưa được sử dụng.")
OTP_SECONDS = 600
INVITE_SECONDS = 7 * 86400


def email_address(value):
    address = text(value, "Email", 5, 254).lower()
    if not re.fullmatch(r"[a-z0-9_+%-]+(?:\.[a-z0-9_+%-]+)*@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,63}", address):
        raise ApiError(400, "Địa chỉ email không hợp lệ.")
    return address


def gmail_sender(settings):
    sender = settings.get("FOLIA_GMAIL_ADDRESS", "").strip()
    password = settings.get("FOLIA_GMAIL_APP_PASSWORD", "").replace(" ", "")

    def send(recipient, subject, content):
        if not sender or not password:
            raise ApiError(503, "Folia chưa cấu hình Gmail để gửi thư. Hãy liên hệ quản trị viên.")
        message = EmailMessage()
        message["From"] = f"Folia <{sender}>"
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(content)
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=12, context=ssl.create_default_context()) as smtp:
                smtp.login(sender, password)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException):
            raise ApiError(503, "Chưa gửi được email. Hãy kiểm tra cấu hình Gmail và thử lại.") from None

    return send


def initialize_accounts(db):
    db.execute("""CREATE TABLE IF NOT EXISTS account_profiles (
        username TEXT PRIMARY KEY REFERENCES users(username), email TEXT UNIQUE NOT NULL,
        display_name TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS users_handle_lookup ON users(lower(username))")
    db.execute("""CREATE TABLE IF NOT EXISTS registration_codes (
        email TEXT PRIMARY KEY, salt TEXT NOT NULL, digest TEXT NOT NULL,
        sent_at BIGINT NOT NULL, attempts INTEGER NOT NULL)""")

    db.execute("""CREATE TABLE IF NOT EXISTS account_settings (
        username TEXT PRIMARY KEY REFERENCES users(username),
        handle TEXT, display_name TEXT NOT NULL)""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS account_settings_handle ON account_settings(lower(handle))")
    db.execute("""CREATE TABLE IF NOT EXISTS password_change_codes (
        username TEXT PRIMARY KEY REFERENCES users(username), salt TEXT NOT NULL,
        digest TEXT NOT NULL, sent_at BIGINT NOT NULL, attempts INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS password_change_attempts (
        username TEXT PRIMARY KEY REFERENCES users(username),
        window_start BIGINT NOT NULL, attempts INTEGER NOT NULL)""")


def initialize_invitations(db):
    db.execute("""CREATE TABLE IF NOT EXISTS email_invitations (
        token_hash TEXT PRIMARY KEY, newsroom_id TEXT NOT NULL REFERENCES newsrooms(id),
        email TEXT NOT NULL, handle TEXT NOT NULL, role TEXT NOT NULL, expires_at BIGINT NOT NULL,
        UNIQUE(newsroom_id, email))""")
    db.execute("CREATE INDEX IF NOT EXISTS email_invitation_recipient ON email_invitations(email)")


def find_handle(db, value):
    # Public login codes can change without moving ownership, memberships or old articles.
    alias = db.execute("SELECT username FROM account_settings WHERE lower(handle)=lower(?)", (value,)).fetchone()
    if alias:
        return alias[0]
    row = db.execute("""SELECT u.username FROM users u LEFT JOIN account_settings a ON a.username=u.username
        WHERE lower(u.username)=lower(?) AND a.handle IS NULL
        ORDER BY CASE WHEN u.username=? THEN 0 ELSE 1 END, u.username LIMIT 1""", (value, value)).fetchone()
    return row[0] if row else None


def handle_in_use(db, value, except_username=None):
    return bool(db.execute("""SELECT username FROM users
        WHERE lower(username)=lower(?) AND username<>?
        UNION ALL SELECT username FROM account_settings
        WHERE lower(handle)=lower(?) AND username<>? LIMIT 1""",
        (value, except_username or "", value, except_username or "")).fetchone())


def find_email(db, address):
    row = db.execute("SELECT username FROM account_profiles WHERE email=?", (address,)).fetchone()
    return row[0] if row else None


def otp_hash(code, salt):
    return hashlib.pbkdf2_hmac("sha256", code.encode(), salt.encode(), 120000).hex()


def issue_code(auth, address):
    address = email_address(address)
    now = int(time.time())
    code = f"{secrets.randbelow(1000000):06d}"
    salt = secrets.token_hex(16)
    with auth.store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if find_email(db, address):
            raise ApiError(409, "Email đã có tài khoản. Hãy đăng nhập.")
        db.execute("DELETE FROM registration_codes WHERE sent_at<=?", (now - OTP_SECONDS,))
        issued = db.execute("""INSERT INTO registration_codes VALUES (?, ?, ?, ?, 0)
            ON CONFLICT(email) DO UPDATE SET salt=excluded.salt, digest=excluded.digest,
            sent_at=excluded.sent_at, attempts=0 WHERE registration_codes.sent_at<=? RETURNING email""",
            (address, salt, otp_hash(code, salt), now, now - 60)).fetchone()
        if not issued:
            raise ApiError(429, "Vui lòng chờ 60 giây trước khi yêu cầu mã mới.")
    try:
        auth.send_mail(address, "Mã xác thực tài khoản Folia",
                       f"Mã xác thực của bạn là {code}. Mã có hiệu lực trong 10 phút.\n"
                       "Nếu bạn không yêu cầu tạo tài khoản, hãy bỏ qua thư này.")
    except Exception:
        with auth.store.connect() as db:
            db.execute("DELETE FROM registration_codes WHERE email=? AND salt=?", (address, salt))
        raise
    return {"sent": True}


def verify_code(db, address, code):
    row = db.execute("SELECT salt, digest, sent_at, attempts FROM registration_codes WHERE email=?",
                     (address,)).fetchone()
    if not row or row[2] + OTP_SECONDS <= time.time() or row[3] >= 5:
        raise ApiError(400, "Mã đã hết hạn hoặc hết lượt thử. Hãy yêu cầu mã mới.")
    if not hmac.compare_digest(otp_hash(code, row[0]), row[1]):
        db.execute("UPDATE registration_codes SET attempts=attempts+1 WHERE email=?", (address,))
        return False
    db.execute("DELETE FROM registration_codes WHERE email=?", (address,))
    return True


def invitation_hash(token):
    return hashlib.sha256(text(token, "Mã lời mời", 32, 128).encode()).hexdigest()


def preview_invitation(db, token):
    row = db.execute("""SELECT i.email, i.handle, n.name, i.role FROM email_invitations i
        JOIN newsrooms n ON n.id=i.newsroom_id WHERE i.token_hash=? AND i.expires_at>?""",
        (invitation_hash(token), int(time.time()))).fetchone()
    if not row:
        raise ApiError(410, "Lời mời đã hết hạn hoặc đã được sử dụng. Hãy đăng nhập để xem lời mời đang chờ.")
    return dict(email=row[0], username=row[1], newsroomName=row[2], role=row[3])


def invite_by_email(auth, newsroom_id, owner, address, handle, role):
    token = secrets.token_urlsafe(32)
    digest = invitation_hash(token)
    now = int(time.time())
    with auth.store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        room = db.execute("SELECT name FROM newsrooms WHERE id=? AND owner=?", (newsroom_id, owner)).fetchone()
        if not room:
            raise ApiError(403, "Chỉ chủ tòa soạn được gửi lời mời.")
        if find_email(db, address):
            raise ApiError(409, "Email vừa đăng ký tài khoản. Hãy gửi lại lời mời bằng email.")
        db.execute("DELETE FROM email_invitations WHERE expires_at<=?", (now,))
        saved = db.execute("""INSERT INTO email_invitations VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(newsroom_id, email) DO NOTHING RETURNING token_hash""",
            (digest, newsroom_id, address, handle, role, now + INVITE_SECONDS)).fetchone()
        if not saved:
            raise ApiError(409, "Email này đã có lời mời đang chờ xác nhận.")
    try:
        auth.send_mail(address, "Lời mời cộng tác trên Folia",
                       f"@{owner} mời bạn tham gia tòa soạn {room[0]}.\n\n"
                       f"Tạo tài khoản và xem lời mời tại {auth.public_url}/#register/{token}\n\n"
                       "Liên kết có hiệu lực trong 7 ngày. Xác thực email rồi chọn Chấp nhận để tham gia.")
    except Exception:
        with auth.store.connect() as db:
            db.execute("DELETE FROM email_invitations WHERE token_hash=?", (digest,))
        raise
    return {"email": address}


def attach_invitations(db, address, username):
    # Only the verified mailbox controls the invitation. A proposed handle is editable.
    rows = db.execute("""SELECT newsroom_id, role FROM email_invitations
                         WHERE email=? AND expires_at>?""", (address, int(time.time()))).fetchall()
    for room_id, role in rows:
        db.execute("""INSERT INTO newsroom_invitations (id, newsroom_id, invitee, status, role, can_publish)
                      VALUES (?, ?, ?, 'pending', ?, ?)""",
                   (uuid4().hex, room_id, username, role, int(role != "writer")))
    db.execute("DELETE FROM email_invitations WHERE email=?", (address,))
