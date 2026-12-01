# SRE Observability and SLO Stack

![ci](https://github.com/sheakimran/sre-observability-slo/actions/workflows/ci.yml/badge.svg)

A runnable local observability platform built around service-level objectives, not just dashboards. One Compose command brings up a checkout API, Prometheus, Alertmanager, Grafana, Loki, Promtail, Tempo, an OpenTelemetry collector, node-exporter and a load generator.

The point is to show the full loop: **define an SLO, measure it, alert on burn rate, investigate with logs and traces, and write the runbook.**

## What this project proves

| Competency | Evidence |
|---|---|
| SLO engineering | Availability and latency SLOs, error-budget math, multi-window burn-rate alerts |
| Prometheus | Recording rules, alert rules, scrape config, service discovery labels, `promtool` validation |
| Alerting | Alertmanager routing, inhibition, webhook receiver, resolved notifications |
| Dashboards | Provisioned Grafana dashboard with availability, budget remaining, burn rate, p95, logs |
| Logs | Loki single-binary store, Promtail Docker discovery and relabeling |
| Tracing | OpenTelemetry SDK in the app, collector pipeline, Tempo storage, Grafana datasource |
| Application instrumentation | RED metrics, business order metrics, histogram buckets aligned to the latency SLO |
| Load testing | k6 thresholds for failed requests, p95, p99 and checks |
| Operations | Smoke test, runbooks, alert-to-dashboard investigation path |
| Containerization | Non-root app and alert-sink Dockerfiles with health checks |

## Architecture

```mermaid
flowchart LR
  K6[k6 load] --> App[Checkout API]
  App -->|/metrics| Prom[Prometheus]
  App -->|OTLP 4318| OTel[OTel Collector] -->|OTLP 4317| Tempo[Tempo]
  Prom -->|alerts| AM[Alertmanager] --> Sink[alert-sink webhook]
  Prom --> Graf[Grafana]
  Loki[Loki] --> Graf
  Tempo --> Graf
  Docker[Docker logs] --> Promtail --> Loki
  Node[node-exporter] --> Prom
```

## Stack

| Component | Version | Role |
|---|---|---|
| Checkout API | FastAPI 0.115 | Instrumented workload, failure and latency injection |
| Prometheus | 2.55.1 | Metrics, recording rules, alert evaluation |
| Alertmanager | 0.27.0 | Grouping, inhibition, webhook delivery |
| Grafana | 11.3.1 | Dashboards, Explore for logs and traces |
| Loki | 3.2.1 | Log aggregation |
| Promtail | 3.2.1 | Docker log discovery and shipping |
| Tempo | 2.6.1 | Distributed trace storage |
| OTel Collector | 0.114.0 | OTLP receiver and trace pipeline |
| k6 | 0.54.0 | Load generation and thresholds |
| node-exporter | 1.8.2 | Host CPU, memory, filesystem metrics |

## Quick start

Prerequisites: Docker Desktop or Docker Engine with Compose v2, Python 3.12 for tests, curl.

```bash
cp .env.example .env
# change GF_ADMIN_PASSWORD in .env
docker compose up -d --build
docker compose ps
./scripts/smoke.sh
```

Open:

| URL | What |
|---|---|
| http://localhost:8000/docs | Checkout API |
| http://localhost:9090 | Prometheus (Status > Targets, Alerts) |
| http://localhost:9093 | Alertmanager |
| http://localhost:3000 | Grafana (admin / value from .env) |
| http://localhost:8081/alerts | Webhook sink received alerts |

Generate load and watch the SLO dashboard:

```bash
make load
# or: docker compose --profile load run --rm k6
```

Trigger a failure game day:

```bash
for i in $(seq 1 60); do curl -s -o /dev/null "http://localhost:8000/api/orders?fail=true"; done
for i in $(seq 1 30); do curl -s -o /dev/null "http://localhost:8000/api/orders?delay_ms=800"; done
```

Wait for `HighErrorRate` (5m), `HighLatencyP95` (10m), or the fast burn-rate alerts (2m). Inspect Alertmanager and the sink, then use Explore in Grafana to pivot from the alert to Tempo traces and Loki logs.

## SLOs

| SLO | Objective | Window | Good event | Bad event |
|---|---|---|---|---|
| Availability | 99.5% | 30 days (7-day proxy locally) | HTTP status not 5xx | HTTP status 5xx |
| Latency | 95% under 300ms | 30 days | request duration <= 300ms | request duration > 300ms |

Error budget for availability: `1 - 0.995 = 0.005` (0.5% of requests may fail). For latency: `1 - 0.95 = 0.05` (5% may be slower than 300ms).

Burn rate = observed bad ratio / budget fraction. A burn rate of 1 exhausts the budget in exactly the SLO window. A burn rate of 14.4 exhausts 2% of a 30-day budget in one hour; it is the fast-burn page. A burn rate of 6 exhausts 5% in six hours; it is the slow-burn ticket.

Full math, thresholds and PromQL: [docs/slo.md](docs/slo.md).

## Alerting model

| Alert | Condition | Severity | Why |
|---|---|---|---|
| SLOAvailabilityBurnRateFast | 1h burn > 14.4 and 5m burn > 14.4 | critical | Page before the budget is gone |
| SLOAvailabilityBurnRateSlow | 6h burn > 6 and 30m burn > 6 | warning | Ticket for a steady leak |
| SLOLatencyBurnRateFast | latency 1h and 5m burn > 14.4 | critical | User-visible slowness |
| SLOAvailabilityBudgetExhausted | 7d availability < 99.5% | warning | Budget already spent |
| HighErrorRate | 5xx ratio > 5% for 5m | warning | Fast symptom signal |
| HighLatencyP95 | p95 > 500ms for 10m | warning | Latency symptom |
| AppDown | scrape target down for 2m | critical | No telemetry is a blind spot |
| NoTraffic | zero requests for 15m | warning | Broken ingress or idle environment |

Alertmanager groups by alertname and severity, inhibits warnings when the same critical alert fires, and sends resolved notifications to the sink. Replace the sink with PagerDuty, Slack or Opsgenie in production.

## Repository layout

```text
app/                         FastAPI service, metrics, OTLP tracing, tests, Dockerfile
alert-sink/                  Minimal webhook receiver for Alertmanager, Dockerfile
observability/
  prometheus/                Scrape config and recording/alert rules
  alertmanager/              Routing and inhibition
  grafana/                   Datasources, dashboard provider, SLO dashboard
  loki/, promtail/           Log storage and collection
  tempo/, otel/              Trace storage and collector pipeline
loadtest/k6.js               Load scenario and thresholds
scripts/                     smoke and validation scripts
docs/                        SLO math, architecture, runbooks
docker-compose.yml           The whole local stack
```

## Local validation

```bash
# Prometheus rules and config
promtool check rules observability/prometheus/rules/*.yml
./scripts/validate.sh

# App tests
cd app && python -m pip install -r requirements-dev.txt
PYTHONPATH=. OTEL_ENABLED=false pytest -q tests

# Dashboard JSON
python -m json.tool observability/grafana/dashboards/slo-overview.json

# Container builds (requires Docker)
docker build -t checkout-api:local ./app
docker build -t alert-sink:local ./alert-sink
docker compose config
```

## Validation performed

| Check | Result |
|---|---|
| promtool check rules (28 recording + 8 SLO + 5 infra) | pass |
| promtool check config | pass |
| App pytest (5 tests) | pass |
| Dashboard JSON parse | pass |
| YAML parse (all configs) | pass |
| amtool check-config | pass |
| docker compose config | not run (Docker unavailable in this workspace) |
| Container image builds | not run (Docker unavailable) |
| Live stack smoke test | not run here; requires Docker and is documented above |

Static checks are real. The live-stack row is deliberately not claimed: this workspace has no Docker daemon, so the Compose stack and images were not started here.

## Troubleshooting

**A container is unhealthy.** `docker compose ps`, `docker compose logs <service>`, then check the health endpoint directly. The app health check uses Python, not curl, because the slim image does not install curl.

**Prometheus target is down.** Open http://localhost:9090/targets. A `connection refused` on `app:8000` means the app is not healthy; a DNS error means the service is not on the Compose network.

**No logs in Grafana.** Promtail needs the Docker socket. On Docker Desktop, confirm the socket is mounted (`/var/run/docker.sock`) and that containers have the `compose_service` label. Query `{service="app"}` in Explore.

**No traces.** Check the collector logs for OTLP export errors, then Tempo. The app exports to `otel-collector:4318`; the collector forwards to `tempo:4317`. A missing trace often means `OTEL_ENABLED=false`.

**Dashboard missing.** Grafana provisioning only runs at startup. Check `docker compose logs grafana` for a provisioning error and confirm the dashboard JSON is mounted at `/var/lib/grafana/dashboards`.

**Port already in use.** Change the host side of the port mapping in `docker-compose.yml`; keep the container side unchanged so service discovery still works.

**Windows node-exporter errors.** The host mounts (`/proc`, `/sys`, `/`) are Linux paths. Docker Desktop usually maps them into its Linux VM; if they fail, remove the node-exporter service for a Windows-only demo and keep the app/SLO path.

## Limitations

- Single-host Compose stack, no HA, no TLS, no authentication on Prometheus/Alertmanager/Loki/Tempo. Do not expose it to the internet.
- Prometheus retention is 15 days; the SLO dashboard uses a 7-day proxy for the 30-day objective. Production should use Thanos, Mimir or a managed Prometheus with 30+ days.
- The alert sink stores at most 100 notifications in memory and loses them on restart.
- Alertmanager has a single receiver and no on-call schedule. Production needs PagerDuty/Slack, escalation policies and silences.
- Node-exporter metrics describe the Docker VM, not the Windows host.
- No Kubernetes manifests; project 01 covers Kubernetes deployment, and project 05 covers chaos testing.

## Interview walkthrough

**Situation:** the team had dashboards but no agreed reliability target, so alerts were either too noisy or missed slow burns.
**Task:** define SLOs, instrument the service, alert on burn rate, and give responders a path from alert to evidence.
**Action:** instrumented the API with RED and business metrics, built recording rules for availability and latency, implemented multi-window burn-rate alerts, provisioned Grafana, and wired logs and traces into the same investigation flow.
**Result:** one command reproduces the stack; alerts fire on user-impacting burn rather than raw CPU; the runbook links each alert to a concrete query and remediation step.

## License

MIT. See LICENSE.
