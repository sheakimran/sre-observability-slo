#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> promtool rules"
promtool check rules observability/prometheus/rules/*.yml

echo "==> promtool config"
(
  cd observability/prometheus
  sed 's#/etc/prometheus/rules/\*\.yml#rules/*.yml#' prometheus.yml > .prometheus.validate.yml
  trap 'rm -f .prometheus.validate.yml' EXIT
  promtool check config .prometheus.validate.yml
)

echo "==> alertmanager config"
if command -v amtool >/dev/null 2>&1; then
  amtool check-config observability/alertmanager/alertmanager.yml
fi

echo "==> YAML parse"
python -c "import glob,yaml; [list(yaml.safe_load_all(open(p, encoding='utf-8'))) for p in glob.glob('**/*.yml', recursive=True)+glob.glob('**/*.yaml', recursive=True)]; print('yaml ok')"

echo "==> dashboard JSON"
python -m json.tool observability/grafana/dashboards/slo-overview.json >/dev/null

echo "==> shell scripts"
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck scripts/*.sh
fi

echo "==> app tests"
(cd app && PYTHONPATH=. OTEL_ENABLED=false pytest -q tests)

echo "==> compose config"
if command -v docker >/dev/null 2>&1; then
  docker compose config >/dev/null
else
  echo "docker not found; skipping compose validation"
fi

echo "validation complete"
