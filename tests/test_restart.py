"""Exercise real HTTP and PostgreSQL across two independent Uvicorn processes."""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from decimal import Decimal
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from app import create_user
from app.models import MerchantTransfer, PaymentSession, User


@contextmanager
def server(engine):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, DATABASE_URL=engine.url.render_as_string(hide_password=False),
               COOKIE_SECURE="false", PAYMENT_TTL_SECONDS="900")
    process = subprocess.Popen(
        [sys.executable, "-I", "-m", "uvicorn", "app.main:app", "--app-dir", ".",
         "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
        env=env,
    )
    try:
        deadline = time.monotonic() + 20
        while process.poll() is None and time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("Uvicorn did not start")
        yield f"http://127.0.0.1:{port}"
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)


@pytest.mark.skipif(not shutil.which("curl"), reason="Requires curl")
def test_restart_payment(postgres, monkeypatch):
    username, password = str(uuid4()), str(uuid4())
    monkeypatch.setattr(create_user, "sessions", lambda: sessionmaker(postgres))
    monkeypatch.setattr("sys.argv", ["create_user", username, "Demo"])
    monkeypatch.setattr("getpass.getpass", lambda prompt: password)
    create_user.main()
    try:
        with TemporaryDirectory() as temp:
            jar = os.path.join(temp, "cookies.txt")

            def call(path, body=None):
                args = ["curl", "-q", "--noproxy", "*", "-fsS", "--max-time", "10",
                        "-b", jar, "-c", jar, base + path]
                if body is not None:
                    args.extend(["-H", "Content-Type: application/json", "--data-binary", "@-"])
                raw = subprocess.check_output(args, input=json.dumps(body).encode() if body is not None else None)
                return json.loads(raw)

            with server(postgres) as base:
                assert call("/health") == {"status": "ok"}
                call("/api/v1/auth/login", {"username": username, "password": password})
                friend = call("/api/v1/friends", {"name": "Bob", "payment_details": "demo-bank:bob"})
                payment = call("/api/v1/payments/scan", {
                    "qr_payload": "countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=restart",
                    "friend_ids": [friend["id"]],
                })
                path = "/api/v1/payments/" + payment["id"]
                pending = call(path + "/confirm", {})
                assert pending["status"] == "awaiting_confirmations"
                assert [p["status"] for p in pending["participants"]] == ["confirmed", "pending"]

            with server(postgres) as base:
                assert call("/api/v1/auth/me")["username"] == username
                assert call(path) == pending
                op = pending["participants"][1]["bank_operation_id"]
                decision = f"/api/v1/simulator/bank/{op}/decision"
                final = call(decision, {"decision": "confirm"})
                assert final["status"] == "completed"
                assert call(decision, {"decision": "confirm"}) == final

            with postgres.connect() as conn:
                rows = conn.execute(select(
                    MerchantTransfer.merchant_details, MerchantTransfer.amount, MerchantTransfer.currency
                ).where(MerchantTransfer.payment_id == UUID(payment["id"]))).all()
                assert rows == [("cafe-demo", Decimal("1200.00"), "RUB")]
    finally:
        with postgres.begin() as conn:
            uid = conn.scalar(select(User.id).where(User.username == username))
            conn.execute(delete(PaymentSession).where(PaymentSession.creator_user_id == uid))
            conn.execute(delete(User).where(User.id == uid))
