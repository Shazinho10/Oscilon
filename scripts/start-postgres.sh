#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$ROOT_DIR/docker-compose.app.yml"
DATABASE_URL="${OSCILON_DATABASE_URL:-postgresql+psycopg://oscilon:oscilon@localhost:5433/oscilon}"

usage() {
  cat <<'EOF'
Usage: scripts/start-postgres.sh [up|down|status|migrate]

  up       Pull Postgres from Docker Hub and start it (default)
  down     Stop Postgres
  status   Show container status
  migrate  Run alembic upgrade head against OSCILON_DATABASE_URL
EOF
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

cmd_up() {
  require_cmd docker
  if ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose is required (docker compose)." >&2
    exit 1
  fi
  echo "Starting Oscilon Postgres (image: postgres:17)..."
  docker compose -f "$COMPOSE_FILE" up -d postgres
  echo
  echo "Postgres is starting."
  echo "Connection URL:"
  echo "  $DATABASE_URL"
  echo
  echo "Next:"
  echo "  1. export OSCILON_DATABASE_URL=\"$DATABASE_URL\""
  echo "  2. ./scripts/start-postgres.sh migrate"
  echo "  3. run Oscilon from the CLI"
}

cmd_down() {
  require_cmd docker
  docker compose -f "$COMPOSE_FILE" down
  echo "Postgres stopped."
}

cmd_status() {
  require_cmd docker
  docker compose -f "$COMPOSE_FILE" ps
}

cmd_migrate() {
  cd "$ROOT_DIR"
  if [[ -x "$ROOT_DIR/.venv/bin/alembic" ]]; then
    "$ROOT_DIR/.venv/bin/alembic" upgrade head
  elif command -v uv >/dev/null 2>&1; then
    uv run alembic upgrade head
  else
    alembic upgrade head
  fi
  echo "Alembic migrations applied."
}

main() {
  local action="${1:-up}"
  case "$action" in
    up) cmd_up ;;
    down) cmd_down ;;
    status) cmd_status ;;
    migrate) cmd_migrate ;;
    -h|--help|help) usage ;;
    *)
      echo "Unknown command: $action" >&2
      usage >&2
      exit 1
      ;;
  esac
}

main "$@"
