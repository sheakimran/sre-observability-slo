"""Checkout API used to demonstrate SLOs, alerting and tracing.

The service exposes RED metrics, business order metrics, health endpoints and
an optional failure path for game days. Traces are exported over OTLP/HTTP.
"""

from __future__ import annotations

import logging
import os
import random
import time
import uuid

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("checkout-api")

app = FastAPI(
    title="Checkout API",
    version="1.0.0",
    description="Small service with RED metrics, business metrics and OTLP traces.",
)

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "HTTP requests by method, path and status",
    ["method", "path", "status"],
)
HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 1.0, 2.0, 5.0),
)
ORDERS = Counter("orders_total", "Orders by result", ["status"])
ORDER_DURATION = Histogram(
    "order_processing_seconds",
    "Order processing time",
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0),
)


def setup_tracing(application: FastAPI) -> None:
    if os.getenv("OTEL_ENABLED", "true").lower() not in {"1", "true", "yes"}:
        return

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4318").rstrip("/")
    if not endpoint.endswith("/v1/traces"):
        endpoint = f"{endpoint}/v1/traces"

    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": "checkout-api",
                "service.version": os.getenv("APP_VERSION", "local"),
                "deployment.environment": os.getenv("ENVIRONMENT", "local"),
            }
        )
    )
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(application)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    if request.url.path == "/metrics":
        return await call_next(request)

    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        elapsed = time.perf_counter() - start
        path = request.url.path
        HTTP_REQUESTS.labels(request.method, path, str(status)).inc()
        HTTP_DURATION.labels(request.method, path).observe(elapsed)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "checkout-api", "version": os.getenv("APP_VERSION", "local")}


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict[str, str]:
    return {"status": "ready"}


@app.get("/api/orders")
def create_order(
    fail: bool = Query(default=False, description="Simulate a downstream failure"),
    delay_ms: int = Query(default=0, ge=0, le=2000, description="Simulate extra latency"),
):
    started = time.perf_counter()
    time.sleep(min(delay_ms, 2000) / 1000.0 + random.uniform(0.005, 0.04))

    if fail:
        ORDERS.labels("failed").inc()
        ORDER_DURATION.observe(time.perf_counter() - started)
        logger.warning("order failed: simulated downstream error")
        return JSONResponse(status_code=503, content={"error": "downstream_unavailable", "retryable": True})

    order_id = str(uuid.uuid4())
    ORDERS.labels("success").inc()
    ORDER_DURATION.observe(time.perf_counter() - started)
    logger.info("order created id=%s", order_id)
    return {
        "id": order_id,
        "status": "confirmed",
        "amount_usd": round(random.uniform(10, 250), 2),
    }


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


setup_tracing(app)
