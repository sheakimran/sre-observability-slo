# Runbooks

All commands assume the Compose stack is running from the repository root.

## First five minutes

```bash
docker compose ps
docker compose logs --tail=100 app prometheus alertmanager
curl -s http://localhost:9090/api/v1/alerts | python -m json.tool
curl -s http://localhost:8081/alerts | python -m json.tool
```

Open Grafana -> SRE -> SLO Overview, then Explore -> Tempo and Loki for the incident window.

## Availability burn rate

Alert: `SLOAvailabilityBurnRateFast` or `SLOAvailabilityBurnRateSlow`.

1. Confirm the burn is real: query `slo:http_error_ratio:rate5m` and `slo:http_availability:burn_rate_1h` in Prometheus.
2. Split by status: `sum by (status) (rate(http_requests_total[5m]))`.
3. Check `AppDown` and target health: http://localhost:9090/targets.
4. Inspect app logs: `docker compose logs --tail=200 app` or Loki `{service="app"}`.
5. Find failing traces in Tempo (service.name=checkout-api) and compare the failing span to a healthy one.
6. If the failure is a recent deploy, roll back; otherwise mitigate the dependency and watch the 5m burn rate fall.
7. Record the timeline and the budget consumed.

Useful queries:

```promql
slo:http_error_ratio:rate5m
slo:http_availability:burn_rate_1h
sum by (status) (rate(http_requests_total[5m]))
topk(5, sum by (path) (rate(http_requests_total{status=~"5.."}[5m])))
```

## Latency burn rate

Alert: `SLOLatencyBurnRateFast`.

1. Confirm p95/p50: `slo:http_latency:p95_5m`, `slo:http_latency:p50_5m`.
2. Check whether the load generator changed: `docker compose logs k6`.
3. Inspect the order endpoint's processing time and the app's downstream calls in Tempo.
4. Look for CPU/memory pressure: `node-exporter` panels or `rate(process_cpu_seconds_total[5m])`.
5. If the latency is self-inflicted by a test (`delay_ms=800`), stop the test; otherwise scale or optimize the slow dependency.
6. Watch the 5m bad ratio return below the budget fraction.

```promql
slo:http_latency_bad:ratio_5m
slo:http_latency:burn_rate_1h
histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le))
```

## Budget exhausted

Alert: `SLOAvailabilityBudgetExhausted`.

1. Confirm the 7-day ratio: `slo:http_availability:ratio_7d`.
2. Identify the largest contributors by path/status over the window.
3. Apply the error-budget policy: freeze risky releases for the service, create a reliability ticket, and assign an owner.
4. Do not reset the metric or shorten the window to make the dashboard green.

## High error rate

Alert: `HighErrorRate`.

1. `sum by (status) (rate(http_requests_total[5m]))` to see whether the errors are 5xx and which code.
2. Check the app's simulated failure flag and downstream dependency health.
3. Search Loki for `level=ERROR` or `order failed`.
4. If the error is caused by a test (`?fail=true`), stop the test and note it in the incident.
5. If a deploy introduced it, roll back and verify the 5xx ratio drops.

## High latency

Alert: `HighLatencyP95`.

1. Compare p50 and p95; a p50 shift suggests a broad slowdown, a p95-only shift suggests a tail dependency.
2. Check the slowest paths: `topk(5, histogram_quantile(0.95, sum by (le, path) (rate(http_request_duration_seconds_bucket[5m]))))`.
3. Inspect Tempo for the slow span and its child spans.
4. Check host CPU, memory and disk on the node-exporter dashboard.
5. Reduce load or fix the dependency; verify p95 returns below 300ms.

## App down

Alert: `AppDown`.

```bash
docker compose ps app
docker compose logs --tail=200 app
curl -v http://localhost:8000/healthz
curl -s http://localhost:9090/api/v1/targets | python -m json.tool
```

Common causes: the container crashed, port 8000 is already in use, the image build failed, or the health check is failing. Restart with `docker compose up -d --build app`; if it still fails, run the image interactively and inspect the traceback.

## No traffic

Alert: `NoTraffic`.

1. Confirm whether the environment is intentionally idle; this alert is noisy outside a load test.
2. Check k6 is running: `docker compose --profile load ps`.
3. Check the app's request counter: `sum(rate(http_requests_total[5m]))`.
4. Check ingress/port mapping and the load generator's `BASE_URL`.
5. If the environment is a demo, silence the alert with a documented expiry rather than deleting the rule.

## Prometheus rule failures

Alert: `PrometheusRuleEvaluationFailures`.

```bash
docker compose logs --tail=200 prometheus
promtool check rules observability/prometheus/rules/*.yml
curl -s http://localhost:9090/api/v1/rules | python -m json.tool
```

A bad PromQL expression or a missing metric can make a rule group fail. Fix the rule, reload Prometheus (`curl -X POST http://localhost:9090/-/reload`), and confirm the failure counter stops increasing.

## Alertmanager or sink not delivering

```bash
docker compose logs --tail=100 alertmanager alert-sink
curl -s http://localhost:9093/api/v2/status | python -m json.tool
curl -s http://localhost:8081/alerts | python -m json.tool
```

Check the webhook URL, the Compose network, and the sink process. Alertmanager retries with backoff; a failed delivery appears in `alertmanager_notifications_failed_total`.

## Reset the demo

```bash
docker compose down -v
docker compose up -d --build
./scripts/smoke.sh
```

`-v` deletes Prometheus, Grafana, Loki and Tempo volumes. That is intentional for a clean demo; do not run it against data you care about.

## Incident note template

```text
Start/end (UTC):
Impact (users, requests, duration):
Detection (alert, dashboard, customer):
SLO and budget consumed:
Timeline:
Root cause:
Mitigation:
What went well:
What was hard:
Action items (owner, due date):
```
