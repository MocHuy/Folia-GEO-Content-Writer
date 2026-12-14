import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.security.auth import Auth
from backend.security.production_auth import bootstrap_admin, require_safe_accounts
from backend.storage.workspace import Store
from backend.security.web_security import WebSecurity


def test_production_bootstrap_does_not_seed_demo_accounts_or_reset_password(tmp_path):
    store = Store(tmp_path / 'production.sqlite3')
    with pytest.raises(ValueError, match='quản trị viên'):
        require_safe_accounts(Auth(store, seed_default_accounts=False))
    assert bootstrap_admin(store, 'folia_admin', 'A long demo passphrase!')
    assert not bootstrap_admin(store, 'folia_admin', 'Different long password!')
    app = create_app(tmp_path / 'production.sqlite3', seed_default_accounts=False,
                     web_security=WebSecurity('https://folia.example.org'))
    require_safe_accounts(app.state.auth)
    client = TestClient(app, base_url='https://folia.example.org')
    assert client.post('/api/auth/login', json={'username': 'folia_admin', 'password': 'A long demo passphrase!'}).status_code == 200
    assert client.post('/api/auth/login', json={'username': 'admin', 'password': '123'}).status_code == 401
    assert {u['username'] for u in app.state.auth.users()} == {'folia_admin'}
    services = app.state.newsroom_services
    response = client.post('/api/newsrooms', json={'name': 'Production room', 'brand': {
        'name': 'Folia', 'description': 'A publishing demo', 'audience': 'Readers', 'voice': 'Clear',
    }})
    assert response.status_code == 201, response.text
    tenant = services.get(response.json()['id'])
    assert tenant.auth.users() == []


def test_production_rejects_existing_weak_demo_accounts_and_privilege_upgrade(tmp_path):
    store = Store(tmp_path / 'legacy.sqlite3')
    with pytest.raises(ValueError, match='mật khẩu demo'):
        require_safe_accounts(Auth(store))
    with pytest.raises(ValueError, match='nâng quyền'):
        bootstrap_admin(store, 'user', 'A long demo passphrase!')
