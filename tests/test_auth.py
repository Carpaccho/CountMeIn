from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import sessionmaker

from app import auth, create_user, db
from app.main import create_app
from app.models import LoginSession, User

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
LOGOUT = "/api/v1/auth/logout"


def test_anonymous_and_csrf():
    with TestClient(create_app()) as client:
        assert client.get(ME).status_code == 401
        assert 'autocomplete="current-password"' in client.get("/").text
        assert client.post(LOGIN, json={}, headers={"Origin": "https://other.invalid"}).status_code == 403
        assert client.post(LOGOUT).status_code == 403
        assert client.post(LOGIN, json={}).status_code == 422


def test_account_lifecycle(postgres, monkeypatch, caplog):
    with postgres.connect() as conn, conn.begin() as transaction:
        factory = sessionmaker(conn, join_transaction_mode="create_savepoint")
        monkeypatch.setattr(db, "sessions", lambda: factory)
        monkeypatch.setattr(create_user, "sessions", lambda: factory)
        username = str(uuid4())
        password = str(uuid4())
        credentials = dict(username=username, password=password)
        monkeypatch.setattr("sys.argv", ["create_user", username, "<Alice>"])
        monkeypatch.setattr("getpass.getpass", lambda _: password)
        create_user.main()
        with pytest.raises(SystemExit):
            create_user.main()
        stored = conn.scalar(select(User.password_hash).where(User.username == username))
        assert stored.startswith("$argon2id$") and password not in stored

        with TestClient(create_app(), base_url="https://testserver") as client:
            for bad in [dict(credentials, password="wrong"), dict(credentials, username="")]:
                assert client.post(LOGIN, json=bad).status_code == 401
            assert client.get(ME).status_code == 401
            result = client.post(LOGIN, json=credentials, headers={"Origin": "https://testserver"})
            assert result.status_code == 200
            assert set(result.json()) == {"id", "username", "display_name"}
            assert result.json()["username"] == username
            cookie = result.headers["set-cookie"].lower()
            assert all(flag in cookie for flag in ["httponly", "samesite=strict", "secure"])
            token = client.cookies[auth.COOKIE]
            assert client.get(ME).json() == result.json()
            assert "&lt;Alice&gt;" in client.get("/").text
            assert client.post(LOGOUT, headers={"Origin": "https://other.invalid"}).status_code == 403
            assert client.post(LOGOUT, headers={"X-CSRF": "1"}).status_code == 204
            assert auth.COOKIE not in client.cookies
            client.cookies.set(auth.COOKIE, token)
            assert client.get(ME).status_code == 401
            client.cookies.clear()
            assert client.post(LOGIN, json=credentials).status_code == 200
            conn.execute(update(LoginSession).where(
                LoginSession.token_hash == auth.token_hash(client.cookies[auth.COOKIE])
            ).values(expires_at=func.now()))
            assert client.get(ME).status_code == 401
            for secret in (password, stored, token):
                assert secret not in caplog.text
        transaction.rollback()
