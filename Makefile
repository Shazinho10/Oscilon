.PHONY: help check-env postgres-up postgres-down postgres-status migrate langfuse-up langfuse-down up down logs

help:
	@echo "Oscilon local services"
	@echo ""
	@echo "  make up              Build and start Postgres + bridge API + web UI"
	@echo "  make down            Stop them"
	@echo "  make logs            Follow their logs"
	@echo "  make check-env       Verify .env has required Langfuse keys"
	@echo "  make postgres-up     Start PostgreSQL only"
	@echo "  make postgres-down   Stop PostgreSQL only"
	@echo "  make postgres-status Show PostgreSQL status"
	@echo "  make migrate         Apply database migrations"
	@echo "  make langfuse-up     Start local Langfuse"
	@echo "  make langfuse-down   Stop local Langfuse"

up:
	docker compose -f docker-compose.app.yml up --build -d

down:
	docker compose -f docker-compose.app.yml down

logs:
	docker compose -f docker-compose.app.yml logs -f

check-env:
	@chmod +x scripts/check-env.sh
	@./scripts/check-env.sh

postgres-up:
	@./scripts/start-postgres.sh up

postgres-down:
	@./scripts/start-postgres.sh down

postgres-status:
	@./scripts/start-postgres.sh status

migrate:
	@./scripts/start-postgres.sh migrate

langfuse-up:
	@chmod +x scripts/start-langfuse.sh
	@./scripts/start-langfuse.sh up

langfuse-down:
	@chmod +x scripts/start-langfuse.sh
	@./scripts/start-langfuse.sh down