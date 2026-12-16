from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from threading import Barrier, Event
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from app import auth, db, lifecycle, main, payment_api
from app.main import create_app, sweep
from app.models import (
    BankOperation,
    Friend,
    MerchantTransfer,
    ParticipantShare,
    PaymentSession,
    User,
)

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
    assert client.post(path + "/reject", headers=headers).json()["status"] == "failed"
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


def operation(payment, index=1):
    op = payment["participants"][index]["bank_operation_id"]
    return f"/api/v1/simulator/bank/{op}/decision"


def transfers(postgres, payment):
    with postgres.connect() as conn:
        return conn.execute(select(
            MerchantTransfer.amount, MerchantTransfer.currency, MerchantTransfer.merchant_details
        ).where(MerchantTransfer.payment_id == UUID(payment["id"]))).all()


def parallel(*actions):
    barrier = Barrier(len(actions))

    def run(action):
        barrier.wait(timeout=10)
        return action()

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(run, actions))


def test_concurrent_confirmations(accounts, postgres):
    client, _, _, friends = accounts
    payment = client.post(SCAN, json={"qr_payload": QR, "friend_ids": friends[:2]}).json()
    path = PAY + payment["id"]
    headers = {"X-CSRF": "1"}
    assert client.post(path + "/confirm", headers=headers).json()["status"] == "awaiting_confirmations"

    def confirm(i):
        return client.post(operation(payment, i), json={"decision": "confirm"})

    results = parallel(lambda: confirm(1), lambda: confirm(2), lambda: confirm(2))
    assert all(r.status_code == 200 for r in results)
    final = client.get(path).json()
    assert final["status"] == "completed"
    assert all(s["status"] == "confirmed" for s in final["participants"])
    assert confirm(2).json() == final
    assert client.post(path + "/reject", headers=headers).json() == final
    assert transfers(postgres, payment) == [(Decimal("1200.00"), "RUB", "cafe-demo")]
    assert client.delete("/api/v1/friends/" + friends[0], headers=headers).status_code == 204
    assert client.get(path).json()["participants"][1]["name"] == "Friend 0"


def test_rejection_and_access(accounts, postgres):
    client, login, _, friends = accounts
    payment = client.post(SCAN, json={"qr_payload": QR, "friend_ids": friends[:1]}).json()
    path = PAY + payment["id"]
    reject = {"decision": "reject"}
    assert client.post(operation(payment, 0), json=reject).status_code == 404
    assert client.post(operation(payment), json={"decision": "unknown"}).status_code == 422
    login(1)
    assert client.post(operation(payment), json=reject).status_code == 404
    assert client.post(path + "/confirm", headers={"X-CSRF": "1"}).status_code == 404
    login(0)
    failed = client.post(operation(payment), json=reject).json()
    assert failed["status"] == "failed"
    assert failed["participants"][1]["status"] == "rejected"
    assert client.post(path + "/confirm", headers={"X-CSRF": "1"}).json() == failed
    assert transfers(postgres, payment) == []


@pytest.mark.parametrize("trigger", ["read", "race", "background", "delete", "repeat"])
def test_deadline(accounts, postgres, monkeypatch, trigger):
    client, _, _, friends = accounts
    data = {"qr_payload": QR, "friend_ids": friends[:1]}
    payment = client.post(SCAN, json=data).json()
    path = PAY + payment["id"]
    headers = {"X-CSRF": "1"}
    client.post(path + "/confirm", headers=headers)
    monkeypatch.setattr(lifecycle, "now", lambda: datetime.fromisoformat(payment["expires_at"]))

    def late():
        return client.post(operation(payment), json={"decision": "confirm"}).json()

    if trigger == "race":
        assert parallel(late, sweep)[0]["status"] == "expired"
    elif trigger == "background":
        finished = Event()

        def observed_sweep():
            sweep()
            finished.set()

        monkeypatch.setattr(main, "sweep", observed_sweep)
        with TestClient(create_app(background=True)):
            assert finished.wait(timeout=10)
    elif trigger == "delete":
        assert client.delete("/api/v1/friends/" + friends[0], headers=headers).status_code == 204
    elif trigger == "repeat":
        assert client.post(SCAN, json=data).json()["status"] == "expired"
    else:
        assert client.get(path).json()["status"] == "expired"

    with postgres.connect() as conn:
        rows = conn.execute(select(ParticipantShare.status, BankOperation.status)
                            .join(BankOperation)
                            .where(ParticipantShare.payment_id == UUID(payment["id"]))
                            .order_by(ParticipantShare.position)).all()
        assert rows == [("confirmed", "confirmed"), ("expired", "expired")]
    assert late()["status"] == "expired"
    assert transfers(postgres, payment) == []


def test_transfer_failure_rolls_back(accounts, postgres, monkeypatch):
    client, _, _, _ = accounts
    payment = client.post(SCAN, json={"qr_payload": QR}).json()
    path = PAY + payment["id"]

    def fail(_):
        raise RuntimeError("Simulated bank failure")

    with monkeypatch.context() as patch:
        patch.setattr(lifecycle.bank, "pay_merchant", fail)
        assert client.post(path + "/confirm", headers={"X-CSRF": "1"}).status_code == 500
    assert client.get(path).json() == payment
    assert transfers(postgres, payment) == []
    assert client.post(path + "/confirm", headers={"X-CSRF": "1"}).json()["status"] == "completed"


def test_opposite_decisions_are_serialized(accounts, postgres):
    client, _, _, _ = accounts
    payment = client.post(SCAN, json={"qr_payload": QR}).json()
    path = PAY + payment["id"]

    def send(action):
        response = client.post(path + "/" + action, headers={"X-CSRF": "1"})
        assert response.status_code == 200
        return response.json()

    first, second = parallel(lambda: send("confirm"), lambda: send("reject"))
    assert first == second == client.get(path).json()
    assert first["status"] in {"completed", "failed"}
    assert len(transfers(postgres, payment)) == int(first["status"] == "completed")


def test_payment_pages_and_preview(accounts, postgres):
    client, login, owner, friends = accounts
    with TestClient(create_app()) as anonymous:
        assert anonymous.get("/payments", follow_redirects=False).status_code == 307
        assert anonymous.post(PAY + "preview", json={"qr_payload": QR}).status_code == 401
    form = client.get("/payments").text
    assert friends[0] in form and friends[2] not in form
    data = {"qr_payload": QR.replace("1200", "100"), "friend_ids": friends[:2]}
    preview = client.post(PAY + "preview", json=data)
    assert preview.json()["amounts"] == ["33.33", "33.33", "33.34"]
    with postgres.connect() as conn:
        assert conn.scalar(select(PaymentSession.id).where(
            PaymentSession.creator_user_id == UUID(owner))) is None
    payment = client.post(SCAN, json=data).json()
    url = "/payments/" + payment["id"]
    assert payment["participants"][1]["bank_operation_id"] in client.get(url).text
    assert url in client.get("/payments").text
    login(1)
    assert client.get(url).status_code == 404
    assert url not in client.get("/payments").text
