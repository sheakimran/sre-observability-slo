#!/usr/bin/env bash
set -euo pipefail

APP_URL="${APP_URL:-http://localhost:8000}"
PROM_URL="${PROM_URL:-http://localhost:9090}"
GRAFANA_URL="${GRAFANA_URL:-http://localhost:3000}"
LOKI_URL="${LOKI_URL:-http://localhost:3100}"
ALERTMANAGER_URL="${ALERTMANAGER_URL:-http://localhost:9093}"
SINK_URL="${SINK_URL:-http://localhost:8081}"

wait_for() {
  local name="$1" url="$2"
  for _ in $(seq 1 60); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      echo "ok: $name"
      return 0
    fi
    sleep 2
  done
  echo "FAILED: $name ($url)" >&2
  return 1
}

wait_for "app" "$APP_URL/healthz"
wait_for "prometheus" "$PROM_URL/-/ready"
wait_for "alertmanager" "$ALERTMANAGER_URL/-/ready"
wait_for "grafana" "$GRAFANA_URL/api/health"
wait_for "loki" "$LOKI_URL/ready"
wait_for "alert-sink" "$SINK_URL/healthz"

echo "--- order success ---"
curl -fsS "$APP_URL/api/orders" | python -m json.tool

echo "--- simulated failure returns 503 ---"
status=$(curl -s -o /dev/null -w '%{http_code}' "$APP_URL/api/orders?fail=true")
test "$status" = "503"

echo "--- metrics ---"
curl -fsS "$APP_URL/metrics" | grep -E '^(orders_total|http_requests_total)' | head -n 10

echo "--- prometheus target health ---"
curl -fsS "$PROM_URL/api/v1/targets?state=active" | python -c 'import json,sys; d=json.load(sys.stdin); [print(t["labels"].get("job"), t["health"]) for t in d["data"]["activeTargets"]]'

echo "smoke test passed"
