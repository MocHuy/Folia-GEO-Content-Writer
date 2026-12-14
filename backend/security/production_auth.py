"""Explicit production account bootstrap. Never reads .env or calls providers."""
import os
import re
import secrets

from backend.security.account_security import validate_password
from backend.security.auth import Auth, DEFAULT_ACCOUNTS
from backend.storage.factory import get_workspace_store


def require_safe_accounts(auth):
    with auth.store.connect() as db:
        if not db.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
            raise ValueError('Chưa có quản trị viên. Chạy python -m backend.security.production_auth trước.')
        for username in DEFAULT_ACCOUNTS:
            row = auth._credentials(db, username)
            if row and auth._matches('123', row):
                raise ValueError('Còn tài khoản dùng mật khẩu demo. Đổi mật khẩu trước khi chạy production.')


def bootstrap_admin(store, username, password):
    if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{2,31}', username or ''):
        raise ValueError('ADMIN_USERNAME cần 3-32 ký tự chữ, số hoặc dấu gạch dưới, bắt đầu bằng chữ.')
    validate_password(password)
    auth = Auth(store, seed_default_accounts=False)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT role FROM users WHERE username=?', (username,)).fetchone()
        if row:
            if row[0] != 'admin':
                raise ValueError('Tên đã thuộc tài khoản khác. Không tự nâng quyền tài khoản có sẵn.')
            return False
        salt = secrets.token_bytes(16)
        db.execute('INSERT INTO users VALUES (?, ?, ?, ?)',
                   (username, salt, auth._hash(password, salt), 'admin'))
        auth._meta(db, username)
    return True


def main():
    dsn = os.environ.get('DATABASE_URL', '').strip()
    if not dsn.startswith(('postgresql://', 'postgres://')):
        raise SystemExit('Bootstrap production cần DATABASE_URL PostgreSQL.')
    store = get_workspace_store(dsn)
    created = bootstrap_admin(store, os.environ.get('ADMIN_USERNAME', 'folia_admin'),
                              os.environ.get('ADMIN_PASSWORD', ''))
    require_safe_accounts(Auth(store, seed_default_accounts=False))
    print('Đã tạo quản trị viên.' if created else 'Đã có quản trị viên; giữ nguyên mật khẩu.')


if __name__ == '__main__':
    main()
