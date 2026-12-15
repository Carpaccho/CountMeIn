from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.orm import sessionmaker

from app import auth, db, payment_api
from app.main import create_app
from app.models import BankOperation, Friend, ParticipantShare, PaymentSession, User

PAY = "/api/v1/payments/"
SCAN = PAY + "scan"
QR = "countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=order-1001"


@pytest.fixture
def accounts(postgres, monkeypatch):
    # Independent connections allow concurrent requests and committed reads.
    factory = sessionmaker(postgres)
    monkeypatch.setattr(db, "sessions", lambda: factory)
    ids = [uuid4(), uuid4()]
    password = str(uuid4())
    with factory.begin() as session:
        for uid in ids:
            session.add(User(id=uid, username=str(uid), display_name="Owner",
                             password_hash=auth.hasher.hash(password)))
        session.flush()
        friends = [uuid4() for _ in range(3)]
        for i, fid in enumerate(friends):
            session.add(Friend(id=fid, owner_user_id=ids[i // 2], name=f"Friend {i}",
                               payment_details=f"demo-bank:f{i}"))
    try:
        with TestClient(create_app()) as client:
            def login(index):
                data = {"username": str(ids[index]), "password": password}
                assert client.post("/api/v1/auth/login", json=data).status_code == 200

            login(0)
            yield client, login, str(ids[0]), [str(f) for f in friends]
    finally:
        with factory.begin() as session:
            session.execute(delete(PaymentSession).where(PaymentSession.creator_user_id.in_(ids)))
            session.execute(delete(User).where(User.id.in_(ids)))


def test_scan_and_history(accounts, postgres):
    client, login, owner, friends = accounts
    data = {"qr_payload": QR, "friend_ids": friends[:2]}
    result = client.post(SCAN, json=data)
    assert result.status_code == 201
    payment = result.json()
    path = PAY + payment["id"]
    assert payment["status"] == "awaiting_confirmations"
    assert datetime.fromisoformat(payment["expires_at"]) > datetime.fromisoformat(payment["created_at"])
    shares = payment["participants"]
    assert [s["participant_id"] for s in shares] == [owner, *friends[:2]]
    assert all(s["amount"] == "400.00" and s["status"] == "pending" for s in shares)
    assert len({s["bank_operation_id"] for s in shares}) == 3
    postgres.dispose()
    with TestClient(create_app()) as restarted:
        assert restarted.get(path).status_code == 401
        restarted.cookies.set(auth.COOKIE, client.cookies[auth.COOKIE])
        assert restarted.get(path).json() == payment
    assert client.post(SCAN, json=data | {"friend_ids": []}).status_code == 409
    assert client.post(SCAN, json=data | {"qr_payload": QR.replace("1200", "1201")}).status_code == 409
    login(1)
    assert client.get(path).status_code == 404
    assert client.post(SCAN, json=data).status_code == 404
    assert client.post(SCAN, json={"qr_payload": QR}).status_code == 201
    login(0)
    friend_path = "/api/v1/friends/" + friends[0]
    headers = {"X-CSRF": "1"}
    assert client.delete(friend_path, headers=headers).status_code == 409
    with postgres.begin() as conn:
        conn.execute(update(PaymentSession).where(
            PaymentSession.id == UUID(payment["id"])).values(status="failed"))
    assert client.delete(friend_path, headers=headers).status_code == 204
    history = client.get(path).json()
    assert history["participants"][1]["friend_id"] is None
    assert history["participants"][1]["name"] == "Friend 0"
    assert client.post(SCAN, json=data).json() == history


def test_atomic_scan(accounts, monkeypatch, postgres):
    client, _, owner, friends = accounts
    data = {"qr_payload": QR, "friend_ids": friends[:2]}
    assert client.post(SCAN, json=data | {"friend_ids": friends}).status_code == 404
    assert client.post(SCAN, json=data | {"shares": []}).status_code == 422
    assert client.post(SCAN, json=data | {"qr_payload": "broken"}).status_code == 422
    request = payment_api.bank.request

    def fail_second(share, details):
        if share.position == 1:
            raise RuntimeError("Simulated failure")
        request(share, details)

    monkeypatch.setattr(payment_api.bank, "request", fail_second)
    assert client.post(SCAN, json=data).status_code == 500
    with postgres.connect() as conn:
        assert conn.scalar(select(PaymentSession.id).where(
            PaymentSession.creator_user_id == UUID(owner))) is None


def test_parallel_scan(accounts, postgres):
    client, _, owner, friends = accounts
    data = {"qr_payload": QR, "friend_ids": friends[:1], "shares": [
        {"participant_id": friends[0], "amount": "500.01"},
        {"participant_id": owner, "amount": "699.99"},
    ]}
    barrier = Barrier(2)

    def send():
        barrier.wait(timeout=10)
        return client.post(SCAN, json=data)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(send) for _ in range(2)]
        a, b = [f.result() for f in results]
    assert sorted([a.status_code, b.status_code]) == [200, 201]
    assert a.json() == b.json()
    with postgres.connect() as conn:
        rows = conn.execute(select(BankOperation.amount, BankOperation.status)
                            .join(ParticipantShare).join(PaymentSession)
                            .where(PaymentSession.creator_user_id == UUID(owner))
                            .order_by(ParticipantShare.position)).all()
        assert rows == [(Decimal("699.99"), "pending"), (Decimal("500.01"), "pending")]


def test_parallel_delete(accounts):
    client, _, _, friends = accounts
    barrier = Barrier(2)

    def scan():
        barrier.wait(timeout=10)
        return client.post(SCAN, json={"qr_payload": QR, "friend_ids": friends[:1]})

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(scan)
        barrier.wait(timeout=10)
        removed = client.delete("/api/v1/friends/" + friends[0], headers={"X-CSRF": "1"})
        assert (future.result().status_code, removed.status_code) in {(201, 409), (404, 204)}
