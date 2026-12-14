"""Offline account security, legacy migration and deployment boundary contracts."""
import re
import hashlib
import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.security.auth import COOKIE, Auth
from backend.security.account_security import PASSWORD_ITERATIONS, WINDOW_SECONDS
from backend.security.web_security import WebSecurity

PASSWORD = 'Garden tea on a rainy afternoon!'
NEW_PASSWORD = 'Quiet mountains and morning clouds!'


@pytest.fixture
def app(tmp_path):
    return create_app(tmp_path / 'accounts.sqlite3')


def client(app, base='http://localhost'):
    return TestClient(app, base_url=base)


def signup(c, name, password):
    messages = []
    c.app.state.auth.send_mail = lambda *message: messages.append(message)
    address = name + '@example.org'
    assert c.post('/api/auth/otp', json={'email': address}).status_code == 200
    code = re.search(r'\d{6}', messages[-1][2])[0]
    return c.post('/api/auth/register', json={'username': name, 'password': password,
                  'email': address, 'displayName': name, 'otp': code, 'role': 'admin'})


def register(c, name='account_test'):
    result = signup(c, name, PASSWORD)
    assert result.status_code == 201, result.text
    return result.json()['recoveryCodes']


def login(c, name='account_test', password=PASSWORD):
    return c.post('/api/auth/login', json={'username': name, 'password': password})


def test_email_and_handle_share_login_throttle_and_profile(app):
    c = client(app)
    register(c)
    assert login(c, 'ACCOUNT_TEST@example.org').json()['displayName'] == 'account_test'
    for identifier in ['account_test', '@ACCOUNT_TEST', 'account_test@example.org', 'ACCOUNT_TEST', '@account_test']:
        assert login(c, identifier, 'incorrect').status_code == 401
    assert login(c, 'ACCOUNT_TEST@example.org').status_code == 429
    assert login(c, '@account_test').status_code == 429


def test_defaults_unchanged_and_new_password_hashes_are_salted(app):
    c = client(app)
    assert login(c, 'admin', '123').status_code == 200
    register(c)
    register(c, 'second_account')
    assert login(c).json()['role'] == 'member'
    with app.state.store.connect() as db:
        rows = db.execute('SELECT salt,password_hash FROM users WHERE username IN (?,?)', ('account_test', 'second_account')).fetchall()
        assert rows[0][0] != rows[1][0] and rows[0][1] != rows[1][1]
        assert db.execute('SELECT iterations FROM auth_password_meta WHERE username=?', ('account_test',)).fetchone()[0] == 600_000


@pytest.mark.parametrize('password', ['short', 'aaaaaaaaaaaaaaa', 'abcdabcdabcdabcd', '123456789012345', 'qwertyuiopasdfgh'])
def test_weak_new_passwords_rejected(app, password):
    c = client(app)
    result = c.post('/api/auth/register', json={'username': 'weak_account', 'password': password})
    assert result.status_code == 400
    assert login(c, 'weak_account', password).status_code == 401


def test_legacy_password_upgrades_without_forcing_a_password_change(app, tmp_path):
    salt = secrets.token_bytes(16)
    legacy = hashlib.pbkdf2_hmac('sha256', PASSWORD.encode(), salt, 260_000)
    with app.state.store.connect() as db:
        db.execute('INSERT INTO users VALUES (?,?,?,?)', ('legacy_account', salt, legacy, 'member'))
    c = client(app)
    assert login(c, 'legacy_account').status_code == 200
    with app.state.store.connect() as db:
        updated = db.execute('SELECT salt,password_hash FROM users WHERE username=?', ('legacy_account',)).fetchone()
        assert updated[1] != legacy
        assert hashlib.pbkdf2_hmac('sha256', PASSWORD.encode(), bytes(updated[0]), PASSWORD_ITERATIONS) == bytes(updated[1])
    restarted = client(create_app(tmp_path / 'accounts.sqlite3'))
    assert login(restarted, 'legacy_account').status_code == 200


def test_login_throttle_persists_and_expires(app, tmp_path, monkeypatch):
    import backend.security.account_security as security
    c = client(app)
    for _ in range(5):
        assert login(c, 'user', 'incorrect').status_code == 401
    blocked = login(c, 'user', '123')
    assert blocked.status_code == 429 and int(blocked.headers['retry-after']) > 0
    restarted = client(create_app(tmp_path / 'accounts.sqlite3'))
    assert login(restarted, 'user', '123').status_code == 429
    now = security.time.time()
    monkeypatch.setattr(security.time, 'time', lambda: now + WINDOW_SECONDS + 1)
    assert login(restarted, 'user', '123').status_code == 200


def test_change_password_rotates_session_and_revokes_other_sessions(app):
    first, second = client(app), client(app)
    register(first)
    assert login(first).status_code == login(second).status_code == 200
    old_token = first.cookies.get(COOKIE)
    result = first.post('/api/auth/change-password', json={'username': 'admin', 'currentPassword': PASSWORD, 'newPassword': NEW_PASSWORD})
    assert result.status_code == 200
    assert first.cookies.get(COOKIE) != old_token
    assert first.get('/api/auth/me').status_code == 200
    assert second.get('/api/auth/me').status_code == 401
    assert login(second).status_code == 401
    assert login(second, password=NEW_PASSWORD).status_code == 200
    assert login(second, 'admin', '123').status_code == 200


def test_cannot_change_without_current_password_or_session(app):
    c = client(app)
    assert c.post('/api/auth/change-password', json={}).status_code == 401
    register(c); login(c)
    assert c.post('/api/auth/change-password', json={'currentPassword': 'wrong', 'newPassword': NEW_PASSWORD}).status_code == 403
    assert login(c).status_code == 200


def test_recovery_codes_only_stored_as_hashes_and_reset_invalidates_all_old_codes(app):
    first, other = client(app), client(app)
    codes = register(first)
    login(first); login(other)
    with app.state.store.connect() as db:
        rows = db.execute('SELECT code_hash FROM auth_recovery WHERE username=?', ('account_test',)).fetchall()
        assert len(rows) == 5 and all(row[0] not in codes for row in rows)
    result = first.post('/api/auth/reset-password', json={
        'username': 'account_test', 'recoveryCode': codes[0], 'newPassword': NEW_PASSWORD})
    assert result.status_code == 200 and len(result.json()['recoveryCodes']) == 5
    assert other.get('/api/auth/me').status_code == 401
    for code in codes:
        assert first.post('/api/auth/reset-password', json={
            'username': 'account_test', 'recoveryCode': code, 'newPassword': PASSWORD}).status_code in (400, 429)
    assert login(first, password=NEW_PASSWORD).status_code == 200


def test_recovery_code_cannot_be_replayed_concurrently(app):
    c = client(app); code = register(c)[0]
    def reset():
        return app.state.auth.reset_password('account_test', code, NEW_PASSWORD)
    from backend.api.errors import ApiError
    def attempt():
        try: reset(); return 200
        except ApiError as error: return error.status
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [200, 400]


def test_generate_recovery_codes_requires_password_and_replaces_old_set(app):
    c = client(app); old = register(c); login(c)
    assert c.post('/api/auth/recovery-codes', json={'password': 'wrong'}).status_code == 403
    codes = c.post('/api/auth/recovery-codes', json={'password': PASSWORD}).json()['recoveryCodes']
    assert set(old).isdisjoint(codes)
    assert c.get('/api/admin/users').status_code == 403


def test_admin_recovery_is_password_protected_targeted_and_expires(app, monkeypatch):
    import backend.security.account_security as security
    member, admin = client(app), client(app)
    register(member); login(member)
    endpoint = '/api/admin/users/account_test/recovery-code'
    assert member.post(endpoint, json={'password': PASSWORD}).status_code == 403
    login(admin, 'admin', '123')
    assert admin.post(endpoint, json={'password': 'wrong'}).status_code == 403
    result = admin.post(endpoint, json={'password': '123'})
    assert result.status_code == 200 and result.json()['expiresIn'] == 900
    assert admin.post('/api/admin/users/admin/recovery-code', json={'password': '123'}).status_code == 403
    now = security.time.time()
    monkeypatch.setattr(security.time, 'time', lambda: now + 901)
    response = member.post('/api/auth/reset-password', json={
        'username': 'account_test', 'recoveryCode': result.json()['recoveryCode'], 'newPassword': NEW_PASSWORD})
    assert response.status_code == 400


def test_public_https_origin_works_but_cross_origin_and_plain_http_do_not(tmp_path):
    app = create_app(tmp_path / 'https.sqlite3', web_security=WebSecurity('https://folio.example.org'))
    https = client(app, 'https://folio.example.org')
    response = https.post('/api/auth/login', json={'username': 'user', 'password': '123'}, headers={'Origin': 'https://folio.example.org'})
    assert response.status_code == 200 and 'secure' in response.headers['set-cookie'].lower()
    assert 'strict-transport-security' in response.headers
    assert https.post('/api/auth/logout', headers={'Origin': 'https://evil.example.org'}).status_code == 403
    assert https.post('/api/auth/logout', headers={'Origin': 'null'}).status_code == 403
    http = client(app, 'http://folio.example.org')
    assert login(http, 'user', '123').status_code == 403
    assert login(client(app, 'https://unknown.example.org'), 'user', '123').status_code == 403


@pytest.mark.parametrize('origin', ['https://*.example.org', 'http://folio.example.org', 'https://user:pass@example.org', 'https://example.org/path'])
def test_invalid_deployment_origins_fail_closed(origin):
    with pytest.raises(ValueError): WebSecurity(origin)


def test_ip_limit_cannot_be_bypassed_by_changing_username_and_forwarded_header(app):
    c = client(app)
    for index in range(30):
        result = c.post('/api/auth/login', json={'username': f'unknown_{index}', 'password': 'wrong'},
                        headers={'X-Forwarded-For': f'192.0.2.{index + 1}'})
        assert result.status_code == 401
    assert login(c, 'another_unknown', 'wrong').status_code == 429


def test_recovery_code_is_bound_to_its_account(app):
    c = client(app)
    codes = register(c)
    register(c, 'other_account')
    result = c.post('/api/auth/reset-password', json={
        'username': 'other_account', 'recoveryCode': codes[0], 'newPassword': NEW_PASSWORD})
    assert result.status_code == 400
    result = c.post('/api/auth/reset-password', json={
        'username': 'account_test', 'recoveryCode': codes[0], 'newPassword': NEW_PASSWORD})
    assert result.status_code == 200


def test_invalid_unicode_credentials_fail_with_validation_error(app):
    import json
    c = client(app)
    result = c.post('/api/auth/login', content=json.dumps({'username': '\ud800', 'password': 'x'}).encode())
    assert result.status_code == 400


def test_eight_character_passwords_work_for_register_change_and_recovery(app):
    c = client(app)
    registered = signup(c, 'short_policy', 'Abcdefg!')
    assert registered.status_code == 201
    code = registered.json()['recoveryCodes'][0]
    assert login(c, 'short_policy', 'Abcdefg!').status_code == 200
    changed = c.post('/api/auth/change-password', json={'currentPassword': 'Abcdefg!', 'newPassword': 'Hijklm@8'})
    assert changed.status_code == 200
    reset = c.post('/api/auth/reset-password', json={
        'username': 'short_policy', 'recoveryCode': code, 'newPassword': 'Defghij$'})
    assert reset.status_code == 200
    assert login(c, 'short_policy', 'Defghij$').status_code == 200


@pytest.mark.parametrize('password,reason', [
    ('Abcde!7', 'tối thiểu 8'), ('abcdefg!', 'in hoa'), ('Abcdefgh', 'đặc biệt'), ('Abc1234 ', 'đặc biệt'),
])
def test_new_password_requirements_apply_to_every_password_write(app, password, reason):
    c = client(app); code = register(c)[0]; login(c)
    requests = [
        ('/api/auth/register', {'username': 'bad_policy', 'password': password}),
        ('/api/auth/change-password', {'currentPassword': PASSWORD, 'newPassword': password}),
        ('/api/auth/reset-password', {'username': 'account_test', 'recoveryCode': code, 'newPassword': password}),
    ]
    for endpoint, body in requests:
        response = c.post(endpoint, json=body)
        assert response.status_code == 400
        assert reason in response.json()['error']
    assert login(c).status_code == 200
