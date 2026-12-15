"""Optional end-to-end check with Playwright and Edge on a test database."""

import socket
import threading
import time
from uuid import uuid4

import uvicorn
from playwright.sync_api import expect, sync_playwright
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from app import auth, db
from app.main import create_app
from app.models import PaymentSession, User


def test_browser_payments(postgres, monkeypatch):
    factory = sessionmaker(postgres)
    monkeypatch.setattr(db, "sessions", lambda: factory)
    uid, password = uuid4(), str(uuid4())
    with factory.begin() as session:
        session.add(User(id=uid, username=str(uid), display_name="Мария",
                         password_hash=auth.hasher.hash(password)))

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(), access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge", headless=True)
                page = browser.new_page(viewport={"width": 375, "height": 812})
                page.set_default_timeout(5000)
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(f"http://127.0.0.1:{port}/")
                page.fill("[name=username]", str(uid))
                page.fill("[name=password]", password)
                page.click("button")
                page.fill("[name=name]", "Анна")
                page.fill("[name=payment_details]", "demo-bank:anna")
                page.click(".add button")
                expect(page.locator("li strong")).to_have_text("Анна")
                page.click("nav a[href='/payments']")

                def prepare():
                    page.click("#example")
                    page.check("input[type=checkbox]:enabled")
                    expect(page.locator("output").first).to_have_text("600.00 ₽")
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

                prepare()
                page.check("[value=manual]")
                fields = page.locator(".amount")
                fields.first.fill("500,25")
                page.click("#scan [type=submit]")
                expect(page.locator("[role=alert]")).to_contain_text("доли")
                fields.last.fill("699.75")
                page.click("#scan [type=submit]")
                expect(page.locator("[data-owner=yes]")).to_contain_text("500.25")
                page.click("[data-owner=yes] [data-action=confirm]")
                expect(page.locator("[data-owner=yes]")).to_contain_text("Подтверждено")
                page.click("[data-owner=no] [data-action=confirm]")
                expect(page.locator("h1")).to_have_text("Оплачено")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.set_viewport_size({"width": 1280, "height": 850})
                page.click("#session a")
                prepare()
                page.click("#scan [type=submit]")
                page.click("[data-owner=no] [data-action=reject]")
                expect(page.locator("h1")).to_have_text("Платёж отклонён")
                monkeypatch.setenv("PAYMENT_TTL_SECONDS", "2")
                page.click("#session a")
                prepare()
                page.click("#scan [type=submit]")
                expect(page.locator("#timer")).to_be_visible()
                expect(page.locator("h1")).to_have_text("Время истекло", timeout=10000)
                expect(page.locator(".actions")).to_have_count(0)
                assert not errors
                browser.close()
        finally:
            server.should_exit = True
            thread.join(5)
            with factory.begin() as session:
                session.execute(delete(PaymentSession).where(PaymentSession.creator_user_id == uid))
                session.execute(delete(User).where(User.id == uid))
