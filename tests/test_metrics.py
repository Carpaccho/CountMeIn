from uuid import uuid4

from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from app.main import create_app


def test_metrics_are_private_and_grouped():
    app = create_app()

    @app.get("/probe")
    def probe():
        raise RuntimeError("private-error")

    with TestClient(app) as client:
        client.cookies.set("session", "private-cookie")
        ids = [str(uuid4()), str(uuid4())]
        for key in ids:
            assert client.get(f"/api/v1/payments/{key}?qr=private-qr").status_code == 401
        assert client.get("/private-login").status_code == 404
        assert client.get("/health").status_code == 200
        assert client.get("/probe").status_code == 500
        response = client.get("/metrics")
        assert response.status_code == 200
        assert response.text == client.get("/metrics").text
        assert all(value not in response.text for value in [*ids, "private-", "/metrics"])
        samples = [s for f in text_string_to_metric_families(response.text) for s in f.samples]
        counts = {(s.labels["route"], s.labels["status"]): s.value for s in samples
                  if s.name == "countmein_http_requests_total"}
        assert counts[("/api/v1/payments/{payment_id}", "401")] == 2
        assert counts[("/health", "200")] == counts[("/probe", "500")] == 1
        assert sum(counts.values()) == 5
        for suffix in ("count", "bucket"):
            assert sum(s.value for s in samples if s.name == "countmein_http_duration_seconds_" + suffix
                       and s.labels.get("le", "+Inf") == "+Inf") == 5
    with TestClient(create_app()) as fresh:
        assert "countmein_http_requests_total{" not in fresh.get("/metrics").text
