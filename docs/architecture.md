# Architecture

## Component map

```text
loadtest/k6 ──HTTP──> app:8000 ──/metrics──> prometheus:9090
                         │                        │
                         │ OTLP/HTTP              │ alerts
                         v                        v
                  otel-collector:4318      alertmanager:9093
                         │                        │
                         │ OTLP/gRPC              │ webhook
                         v                        v
                    tempo:3200              alert-sink:8080

promtail (docker.sock) ──> loki:3100
node-exporter:9100 ──> prometheus
prometheus + loki + tempo ──> grafana:3000
```

## Startup and dependencies

1. Loki and Tempo start with local filesystem storage.
2. The OTel collector starts and waits for Tempo.
3. The app starts, exposes metrics, and exports traces to the collector.
4. Prometheus starts with the app and Alertmanager as dependencies.
5. Grafana starts after Prometheus, Loki and Tempo; provisioning loads datasources and the SLO dashboard.
6. Promtail discovers Docker containers through the socket and ships their logs to Loki.
7. k6 is opt-in through the `load` profile so a normal `docker compose up` does not generate traffic.

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Compose, not Kubernetes | A reviewer can run the whole stack with one command | No HA, no rolling upgrades, no pod-level scheduling |
| Prometheus local TSDB | Simple, no external dependencies, supports PromQL and rules | 15-day retention; no long-term storage or HA |
| Single-binary Loki | Low resource use and easy local operation | Not horizontally scalable; filesystem storage |
| Tempo local backend | Traces work without object storage | No durability or retention guarantees |
| OTel collector in the middle | Apps do not need to know the tracing backend; batching and retries live in one place | One more hop and config surface |
| Alert sink webhook | Demonstrates the real delivery path without external credentials | In-memory, no paging, no escalation |
| Provisioned dashboard | Reviewable as code, reproducible on every start | UI edits are overwritten on restart |
| 7-day dashboard window | Fits the local 15-day retention | Not the 30-day production SLO |

## Resource profile

On a laptop, expect roughly 1.5-2.5 GB of RAM for the core stack (Prometheus, Grafana, Loki, Tempo, collector, app). Interface and disk usage grow with retention and trace volume. k6 adds load and should be run deliberately.

## Failure modes

| Failure | Symptom | Recovery |
|---|---|---|
| App down | Prometheus target down, `AppDown` alert | Restart app; inspect logs; check port/health |
| Collector down | Traces stop, app metrics still work | Restart collector; app buffers spans in memory briefly |
| Tempo down | Collector export errors; trace search empty | Restart Tempo; check volume permissions |
| Loki down | Promtail retries; logs panel empty | Restart Loki; check disk and config |
| Prometheus down | Grafana shows no data; no alerts | Restart Prometheus; check TSDB volume and config |
| Alertmanager down | Alerts evaluate but are not delivered | Restart; check config and sink |
| Sink down | Alertmanager retries; notifications fail metric rises | Restart; check webhook URL |
| Disk full | Prometheus/Loki/Tempo fail to write | Free space or reduce retention; restart |

## Security

- The stack binds to localhost ports; do not expose it to the internet as-is.
- Grafana admin password comes from `.env`; the default is insecure by design and must be changed.
- Promtail mounts the Docker socket read-only. The socket is still a powerful interface; in production use a node-level log agent or the Loki Docker driver with a restricted socket proxy.
- No TLS between services; Compose network isolation is the only boundary.
- The app runs as UID 10001 with no added capabilities.
- The alert sink accepts unauthenticated POSTs on the Compose network. Do not publish it beyond localhost.

## Production evolution

1. Replace local Prometheus with a managed or HA Prometheus (Mimir, Thanos, AMP) and 30+ day retention.
2. Store Loki chunks and Tempo blocks in S3/GCS with retention policies.
3. Run Alertmanager in HA with a gossip cluster and route to PagerDuty/Slack.
4. Put Grafana behind SSO and TLS; disable anonymous access.
5. Add synthetic probes and real-user monitoring to complement server-side SLIs.
6. Ship the app as a Kubernetes Deployment with the same metrics and OTLP settings; project 01 provides the platform.
7. Add runbook links and dashboard URLs to every alert annotation.
