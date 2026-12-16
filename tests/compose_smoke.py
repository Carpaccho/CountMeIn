"""Run from the repository root with Docker Compose and a free port 8000."""

import json
import os
import secrets
import shutil
import subprocess
import time
from http.cookiejar import CookieJar
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

BASE = "http://127.0.0.1:8000"
FRIENDS = "/api/v1/friends"


def login(password):
    client = build_opener(HTTPCookieProcessor(CookieJar()))
    data = json.dumps({"username": "demo", "password": password}).encode()
    client.open(Request(BASE + "/api/v1/auth/login", data, {"Content-Type": "application/json"}), timeout=5)
    return client


def wait_ready():
    for _ in range(60):
        try:
            with build_opener().open(BASE + "/health", timeout=2) as response:
                assert json.load(response) == {"status": "ok"}
                return
        except OSError:
            time.sleep(1)
    raise RuntimeError("API did not start")


def wait_metric(expr, expected):
    url = "http://127.0.0.1:9090/api/v1/query?" + urlencode({"query": expr})
    for _ in range(60):
        try:
            results = json.load(build_opener().open(url, timeout=4))["data"]["result"]
            if results and expected(float(results[0]["value"][1])):
                print(expr, results[0]["value"][1], flush=True)
                return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError(f"Missing metric: {expr}")


def check_monitoring(run, client, friend):
    up = 'up{job="countmein"}'
    wait_metric(up, lambda x: x == 1)
    for i in range(16):
        assert json.load(client.open(BASE + FRIENDS, timeout=5)) == [friend]
        if i % 3 == 0:
            try:
                build_opener().open(BASE + FRIENDS, timeout=5)
            except HTTPError as exc:
                assert exc.code == 401
            else:
                raise AssertionError("Anonymous request did not fail")
        time.sleep(1)
    for code in ("200", "401"):
        wait_metric('sum(increase(countmein_http_requests_total{route="/api/v1/friends",status="'
                    + code + '"}[1m]))', lambda x: x > 0)
    run("stop", "api")
    wait_metric(up, lambda x: x == 0)
    time.sleep(6)
    run("start", "api")
    wait_ready()
    wait_metric(up, lambda x: x == 1)
    assert json.load(client.open(BASE + FRIENDS, timeout=5)) == [friend]
    dashboard = "http://127.0.0.1:3000/api/dashboards/uid/countmein"
    panels = json.load(build_opener().open(dashboard, timeout=5))["dashboard"]["panels"]
    assert len(panels) == 9
    for panel in panels:
        for target in panel["targets"]:
            expr = target["expr"].replace("$__range", "2m")
            wait_metric(expr, lambda x: x >= 0)
    if os.environ.get("DASHBOARD_PNG"):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1600, "height": 1024})
            end = int(time.time() * 1000)
            page.goto(f"http://127.0.0.1:3000/d/countmein/http?from={end-120000}&to={end}&theme=dark")
            page.get_by_text("Всего запросов", exact=True).first.wait_for()
            page.wait_for_timeout(6000)
            page.screenshot(path=os.environ["DASHBOARD_PNG"], full_page=True)
            browser.close()


def verify(root, image=None):
    project = "smoke" + secrets.token_hex(6)
    env = dict(os.environ, DATABASE_URL="invalid-local-url", COMPOSE_PROJECT_NAME=project)
    db_password = secrets.token_hex(24)
    (root / ".env.compose").write_text((root / ".env.compose.example").read_text().replace(
        "POSTGRES_PASSWORD=", "POSTGRES_PASSWORD=" + db_password))
    (root / ".env").write_text("DATABASE_URL=invalid-local-url\n")
    files = ["-f", "docker-compose.yml"]
    up = ["up", "-d"]
    if image:
        env["COUNTMEIN_IMAGE"] = image
        files.extend(["-f", "compose.release.yml"])
        up.append("--no-build")

    def compose(*args, **kwargs):
        return subprocess.run(["docker", "compose", "-p", project, *files, *args],
                              cwd=root, env=env, text=True, **kwargs)

    def run(*args, **kwargs):
        return compose(*args, check=True, **kwargs)

    def sql(statement):
        run("exec", "-T", "db", "psql", "-U", "countmein", "-v", "ON_ERROR_STOP=1", "-c", statement)

    run("config", "--quiet")
    try:
        run(*up, "--wait", "db")
        sql("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY); "
            "INSERT INTO alembic_version VALUES ('invalid_revision')")
        assert compose(*up).returncode != 0
        logs = run("logs", "migrate", capture_output=True).stdout
        assert "Migration failed" in logs and db_password not in logs and "postgresql" not in logs
        assert not run("ps", "--status", "running", "-q", "api", capture_output=True).stdout.strip()
        print("Invalid migration blocked API startup", flush=True)
        sql("DROP TABLE alembic_version")
        run("down")
        run(*up)
        wait_ready()
        run("ps", "-a")
        if image:
            expected = subprocess.check_output(["docker", "image", "inspect", "-f", "{{.Id}}", image])
            for service in ("migrate", "api"):
                container = run("ps", "-aq", service, capture_output=True).stdout.strip()
                assert subprocess.check_output(["docker", "inspect", "-f", "{{.Image}}", container]) == expected
            print("API and migrations both use the requested image", flush=True)
        assert run("port", "api", "8000", capture_output=True).stdout.strip() == "127.0.0.1:8000"
        db_id = run("ps", "-q", "db", capture_output=True).stdout.strip()
        bindings = subprocess.check_output(
            ["docker", "inspect", "--format", "{{json .HostConfig.PortBindings}}", db_id])
        assert not json.loads(bindings)
        run("exec", "-T", "api", "python", "-c",
            "import os; from pathlib import Path; assert os.getuid() != 0; "
            "assert not list(Path('/srv').rglob('.env*'))")
        password = secrets.token_hex(24)
        run("run", "--rm", "--no-deps", "-T", "api", "python", "-c",
            "import sys,getpass; p=sys.stdin.read(); getpass.getpass=lambda prompt:p; "
            "from app.create_user import main; main()", "demo", "Demo", input=password)
        client = login(password)
        assert json.load(client.open(BASE + FRIENDS, timeout=5)) == []
        print("Health and authenticated friends returned HTTP 200", flush=True)
        assert "/health" in json.load(client.open(BASE + "/openapi.json", timeout=5))["paths"]
        assert b"<html" in client.open(BASE + "/", timeout=5).read()
        assert b"/api/v1/payments/" in client.open(BASE + "/payments", timeout=5).read()
        data = {"name": "Alice", "payment_details": "demo-bank:private-009"}
        friend = json.load(client.open(Request(BASE + FRIENDS, json.dumps(data).encode(),
                                               {"Content-Type": "application/json"}), timeout=5))
        assert friend["name"] == data["name"]
        run("down")
        run(*up)
        wait_ready()
        client = login(password)
        assert json.load(client.open(BASE + FRIENDS, timeout=5)) == [friend]
        print("HTTP, templates, JavaScript and friend persistence passed")
        if not image or os.environ.get("DASHBOARD_PNG"):
            check_monitoring(run, client, friend)
    finally:
        # Only the randomly named disposable test project owns this volume.
        run("down", "--volumes")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        root = Path(directory)
        image = os.environ.get("COUNTMEIN_IMAGE")
        shutil.copytree("grafana", root / "grafana")
        for filename in ("docker-compose.yml", ".env.compose.example", "prometheus.yml"):
            (root / filename).write_bytes(Path(filename).read_bytes())
        if image:
            shutil.copy("compose.release.yml", root)
        else:
            for filename in ("Dockerfile", ".dockerignore", "requirements.txt", "alembic.ini"):
                shutil.copy(filename, root)
            for folder in ("app", "migrations"):
                shutil.copytree(folder, root / folder)
        verify(root, image)
