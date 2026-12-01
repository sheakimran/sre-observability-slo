import os

os.environ["OTEL_ENABLED"] = "false"
os.environ.setdefault("APP_VERSION", "test")

from fastapi.testclient import TestClient  # noqa: E402

import app as service  # noqa: E402

client = TestClient(service.app)


def test_health_and_readiness():
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_root_reports_version():
    body = client.get("/").json()
    assert body["service"] == "checkout-api"
    assert body["version"] == "test"


def test_order_success():
    response = client.get("/api/orders")
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"


def test_order_failure():
    response = client.get("/api/orders?fail=true")
    assert response.status_code == 503
    assert response.json()["retryable"] is True


def test_metrics_exposes_red_and_business_metrics():
    client.get("/api/orders")
    client.get("/api/orders?fail=true")
    body = client.get("/metrics").text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds_bucket" in body
    assert 'orders_total{status="failed"}' in body
