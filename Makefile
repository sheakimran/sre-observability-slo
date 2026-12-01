.PHONY: up down logs ps load smoke test validate reset

up:
	docker compose up -d --build

down:
	docker compose down

reset:
	docker compose down -v

logs:
	docker compose logs -f --tail=100

ps:
	docker compose ps

load:
	docker compose --profile load run --rm k6

smoke:
	./scripts/smoke.sh

test:
	cd app && PYTHONPATH=. OTEL_ENABLED=false pytest -q tests

validate:
	./scripts/validate.sh
