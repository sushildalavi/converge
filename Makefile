.PHONY: up down load check test-backend test-frontend test-worker test-event-backend ci

up:
	docker compose up --build -d

down:
	docker compose down -v --remove-orphans

load:
	python3 scripts/load_test.py

check:
	./scripts/checkState.sh

test-backend:
	cd api && pytest app/tests/ -v --ignore=app/tests/test_smoke_e2e.py

test-frontend:
	cd frontend && npm run typecheck && npm run build

test-worker:
	cd worker && go test ./... && go build ./...

test-event-backend:
	cd event_backend && go test ./...

ci: test-backend test-frontend test-worker test-event-backend
