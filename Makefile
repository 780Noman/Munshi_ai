PY := python3.12
VENV := .venv
BIN := $(VENV)/bin

.PHONY: install api worker dashboard test lint fmt db-migrate seed simulate

install:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -U pip
	$(BIN)/pip install -e packages/shared -e apps/api[dev] -e apps/worker
	cd apps/dashboard && npm install

api:
	$(BIN)/uvicorn munshi_api.main:app --reload --port $${API_PORT:-8000}

worker:
	$(BIN)/arq munshi_worker.main.WorkerSettings

dashboard:
	cd apps/dashboard && npm run dev

test:
	$(BIN)/pytest tests -x -q

lint:
	$(BIN)/ruff check apps packages tests scripts
	$(BIN)/mypy apps/api/munshi_api apps/worker/munshi_worker packages/shared/munshi_shared

fmt:
	$(BIN)/ruff format apps packages tests scripts

db-migrate:
	@for f in supabase/migrations/*.sql; do \
		echo "applying $$f"; \
		psql "$$DATABASE_URL" -v ON_ERROR_STOP=1 -f $$f; \
	done

seed:
	psql "$$DATABASE_URL" -v ON_ERROR_STOP=1 -f supabase/seed.sql

simulate:
	$(BIN)/python scripts/simulate_webhook.py
