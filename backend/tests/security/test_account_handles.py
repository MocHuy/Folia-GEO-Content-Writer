"""Offline username contracts, including compatibility with existing accounts."""
import pytest
from fastapi.testclient import TestClient

from backend.security import account_email as mail
from backend.app import create_app
from backend.tests.newsroom.test_newsrooms import room_payload


@pytest.mark.parametrize('handle', ['a', '_', '_quynh', 'wuindapoet', 'quynh.19', 'A' * 30])
def test_allowed_new_handles(handle):
    assert mail.HANDLE.fullmatch(handle)


@pytest.mark.parametrize('handle', ['', '.name', 'name.', 'a..b', 'bad-name', 'a b', 'quỳnh', 'a@b', 'a' * 31, 'name\n'])
def test_disallowed_new_handles(handle):
    assert not mail.HANDLE.fullmatch(handle)


def test_api_rules_and_short_handle_invitation(tmp_path):
    app = create_app(tmp_path / 'handles.db')
    guest = TestClient(app, base_url='http://localhost')
    for handle in ['bad-name', '.name', 'a' * 31]:
        check = guest.post('/api/auth/check', json={'username': handle})
        signup = guest.post('/api/auth/register', json={'username': handle, 'password': 'Abcdefg!'})
        assert check.status_code == signup.status_code == 400
        assert check.json()['error'] == signup.json()['error'] == mail.HANDLE_RULES
    app.state.auth.register('a', 'Abcdefg!')
    assert guest.post('/api/auth/login', json={'username': 'a', 'password': 'Abcdefg!'}).is_success
    assert guest.post('/api/auth/login', json={'username': 'user', 'password': '123'}).is_success
    room = guest.post('/api/newsrooms', json=room_payload('Short handle')).json()
    assert guest.post(f"/api/newsrooms/{room['id']}/invitations", json={'username': '@a'}).status_code == 201


def test_legacy_handle_still_logs_in_and_can_be_invited(tmp_path):
    app = create_app(tmp_path / 'legacy-handles.db')
    with app.state.store.connect() as db:
        db.execute("INSERT INTO users SELECT 'old-name', salt, password_hash, 'member' FROM users WHERE username='user'")
    guest = TestClient(app, base_url='http://localhost')
    assert guest.post('/api/auth/check', json={'username': 'old-name'}).json() == {'available': False}
    assert guest.post('/api/auth/login', json={'username': 'old-name', 'password': '123'}).is_success
    assert guest.post('/api/auth/login', json={'username': 'user', 'password': '123'}).is_success
    room = guest.post('/api/newsrooms', json=room_payload('Legacy handle')).json()
    assert guest.post(f"/api/newsrooms/{room['id']}/invitations", json={'username': 'old-name'}).status_code == 201
