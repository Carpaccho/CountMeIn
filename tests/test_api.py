import json

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_and_docs():
    with TestClient(create_app()) as client:
        health = client.get("/health")
        assert health.status_code == 201
        assert health.json() == {"status": "ok"}
        assert "Swagger UI" in client.get("/docs").text
        schema = client.get("/openapi.json")
        assert schema.status_code == 200
        paths = schema.json()["paths"]
        assert "get" in paths["/health"]
        assert "get" in paths["/api/v1/friends"]


def test_errors_and_logs(caplog):
    app = create_app()

    @app.get("/probe")
    def probe(value: int):
        raise RuntimeError("private-data")

    with TestClient(app) as client:
        client.cookies.set("session", "private-data")
        for path, status, code in [
            ("/missing", 404, "http_404"),
            ("/probe?value=private-data", 422, "validation_error"),
            ("/probe?value=1", 500, "internal_error"),
        ]:
            response = client.get(path)
            assert response.status_code == status
            assert response.json()["error"]["code"] == code
            assert "private-data" not in response.text

    events = [r.message for r in caplog.records if r.name == "countmein"]
    assert "private-data" not in "".join(events)
    assert [json.loads(e)["status"] for e in events if '"request"' in e] == [404, 422, 500]
