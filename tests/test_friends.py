from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app import auth, db
from app.main import create_app
from app.models import User

URL = "/api/v1/friends"
DATA = {"name": "  Алиса <A> ", "payment_details": "demo-bank:private-009"}
HEADERS = {"X-CSRF": "1"}


def test_friends_require_login():
    with TestClient(create_app()) as client:
        assert client.get(URL).status_code == 401
        assert client.post(URL, json=DATA).status_code == 401
        assert client.delete(f"{URL}/{uuid4()}", headers=HEADERS).status_code == 401


def test_private_address_books(postgres, monkeypatch):
    with postgres.connect() as conn, conn.begin() as transaction:
        factory = sessionmaker(conn, join_transaction_mode="create_savepoint")
        monkeypatch.setattr(db, "sessions", lambda: factory)
        password = str(uuid4())
        first, second = str(uuid4()), str(uuid4())
        with factory.begin() as session:
            for username in [first, second]:
                session.add(User(username=username, display_name=username,
                                 password_hash=auth.hasher.hash(password)))

        with TestClient(create_app()) as client:
            def login(username):
                result = client.post("/api/v1/auth/login", json=dict(username=username, password=password))
                assert result.status_code == 200
                return result.json()["id"]

            owner = login(first)
            assert client.cookies.get(auth.COOKIE)
            initial = client.get(URL)
            assert initial.status_code == 200
            assert initial.json() == []
            for invalid in [dict(name="  "), dict(payment_details="1234"), dict(owner_user_id=owner)]:
                assert client.post(URL, json=DATA | invalid).status_code == 422
            result = client.post(URL, json=DATA)
            assert result.status_code == 201
            friend = result.json()
            assert friend["name"] == "Алиса <A>"
            assert friend["payment_details"] == DATA["payment_details"]
            path = f"{URL}/{friend['id']}"
            assert "Алиса &lt;A&gt;" in client.get("/").text

            login(second)
            assert client.get(URL).json() == []
            assert DATA["payment_details"] not in client.get("/").text
            assert client.delete(path, headers=HEADERS).status_code == 404

            login(first)
            assert client.get(URL).json() == [friend]
            assert client.delete(path, headers={"Origin": "https://other.invalid"}).status_code == 403
            assert client.delete(path, headers=HEADERS).status_code == 204
            assert client.delete(path, headers=HEADERS).status_code == 404
            assert client.get(URL).json() == []
        transaction.rollback()
