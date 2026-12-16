"""Acceptance and load measurement against a fresh stage-6 Compose project."""
import csv
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)

BASE = "http://127.0.0.1:8000"
ROUTES = ("/health", "/api/v1/friends")


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def acceptance():
    client = build_opener(ProxyHandler({}), LocalOnly(), HTTPCookieProcessor(CookieJar()))

    def call(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = Request(BASE + path, data, {"Content-Type": "application/json"})
        with client.open(req, timeout=5) as response:
            return json.load(response)

    try:
        call(ROUTES[1])
    except HTTPError as exc:
        assert exc.code == 401
    else:
        raise AssertionError("Anonymous friends request succeeded")
    call("/api/v1/auth/login", {"username": os.environ["COUNTMEIN_USER"],
                                "password": os.environ["COUNTMEIN_PASSWORD"]})
    friend = call(ROUTES[1], {"name": "Stage7", "payment_details": "demo-bank:stage7"})
    payment = call("/api/v1/payments/scan", {
        "qr_payload": "countmein://pay?merchant=cafe-demo&amount=1200.00&currency=RUB&ref=stage7",
        "friend_ids": [friend["id"]],
    })
    path = "/api/v1/payments/" + payment["id"]
    pending = call(path + "/confirm", {})
    assert pending["status"] == "awaiting_confirmations"
    op = next(p["bank_operation_id"] for p in pending["participants"] if p["status"] == "pending")
    call(f"/api/v1/simulator/bank/{op}/decision", {"decision": "confirm"})
    assert call(path)["status"] == "completed"


def measure(rows, start, end):
    selected = [r for r in rows if start <= int(r["timeStamp"]) < end and r["label"] in ROUTES]
    table = []
    for route in ROUTES:
        samples = [r for r in selected if r["label"] == route]
        latency = sorted(int(r["elapsed"]) for r in samples)
        if not latency:
            raise ValueError(f"No samples for {route}")
        n = len(samples)
        errors = sum(r["success"] != "true" for r in samples)
        table.append([route, n, round(n * 1000 / (end - start), 3), round(statistics.mean(latency), 2),
                      latency[math.ceil(.95 * n) - 1], latency[-1], errors, round(100 * errors / n, 3)])
    return selected, table


def main():
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=False, parents=True)
    jmeter = shutil.which("jmeter")
    if not jmeter:
        raise SystemExit("Install JMeter 5.6.3 and add its bin directory to PATH")
    acceptance()
    with tempfile.TemporaryDirectory() as temp:
        for users, ramp, duration in [(1, 0, 25), (5, 30, 222)]:
            jtl = Path(temp, f"{users}.jtl")
            subprocess.run([jmeter, "-n", "-t", str(Path(__file__).with_name("countmein.jmx")),
                            "-l", str(jtl), "-j", str(Path(temp, "jmeter.log")),
                            "-Jjmeter.save.saveservice.output_format=csv", "-Jsampleresult.timestamp.start=true",
                            "-Jjmeter.save.saveservice.timestamp_format=ms",
                            f"-Jusers={users}", f"-Jramp={ramp}", f"-Jduration={duration}"], check=True)
            with jtl.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            logins = [r for r in rows if r["label"] == "login"]
            if len(logins) != users or any(r["success"] != "true" for r in logins):
                raise ValueError(f"{users}-user run expected {users} successful logins, got " +
                                 str([(r["responseCode"], r["success"]) for r in logins]))
            if users == 1 and (any(r["success"] != "true" for r in rows)
                               or not set(ROUTES) <= {r["label"] for r in rows}):
                raise ValueError("Pilot failed: " + str([(r["label"], r["responseCode"]) for r in rows]))
        banner = subprocess.check_output([jmeter, "-v", "-j", str(Path(temp, "version.log"))],
                                         text=True, errors="replace")
        version = re.search(r"\b\d+\.\d+\.\d+\s*$", banner, re.MULTILINE)
        if version is None:
            raise ValueError("Missing version in JMeter banner")
        start = min(int(r["timeStamp"]) for r in logins) + 30000
        end = start + 180000
        if any(int(r["timeStamp"]) + int(r["elapsed"]) > start for r in logins):
            raise ValueError("Login extended into measurement window")
        if max(int(r["timeStamp"]) for r in rows) < end:
            raise ValueError("Run ended before measurement window closed")
        selected, table = measure(rows, start, end)
    with (out / "samples.jtl").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, ["timeStamp", "elapsed", "label", "responseCode", "success"],
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(selected)
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer_csv = csv.writer(stream)
        writer_csv.writerow(["route", "count", "RPS", "mean_ms", "p95_ms", "max_ms", "errors", "errors_pct"])
        writer_csv.writerows(table)
    url = f"http://127.0.0.1:3000/d/countmein/http?from={start}&to={end}&theme=dark"
    (out / "run.txt").write_text("\n".join([platform.platform(), f"CPU threads: {os.cpu_count()}",
        str(datetime.fromtimestamp(start / 1000, UTC)), str(datetime.fromtimestamp(end / 1000, UTC)), url,
        subprocess.check_output(["java", "-version"], stderr=subprocess.STDOUT, text=True),
        "Apache JMeter " + version.group().strip()]), encoding="utf-8")
    prom = build_opener(ProxyHandler({}), LocalOnly())
    with (out / "comparison.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["route", "jmeter_count", "prometheus_increase", "difference"])
        for route, count, *_ in table:
            query = 'sum(increase(countmein_http_requests_total{route="' + route + '"}[180s]))'
            params = urlencode({"query": query, "time": end / 1000})
            with prom.open("http://127.0.0.1:9090/api/v1/query?" + params, timeout=5) as response:
                result = json.load(response)["data"]["result"]
            estimate = float(result[0]["value"][1])
            writer.writerow([route, count, round(estimate, 2), round(estimate - count, 2)])
    print(url)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL") or None)
        page = browser.new_page(viewport={"width": 1600, "height": 1024})
        page.goto(url)
        page.get_by_text("Всего запросов", exact=True).first.wait_for()
        page.wait_for_timeout(6000)
        page.screenshot(path=out / "grafana.png", full_page=True)
        browser.close()


if __name__ == "__main__":
    main()
