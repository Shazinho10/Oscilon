#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LANGFUSE_DIR="${OSCILON_LANGFUSE_DIR:-$ROOT_DIR/.langfuse}"
LANGFUSE_REPO="${OSCILON_LANGFUSE_REPO:-https://github.com/langfuse/langfuse.git}"
LANGFUSE_URL="${OSCILON_LANGFUSE_URL:-http://localhost:3000}"

usage() {
  cat <<'EOF'
Usage: scripts/start-langfuse.sh [up|down|status]

  up       Clone Langfuse (if needed) and start Docker Compose (default)
  down     Stop the Langfuse stack
  status   Show compose service status

Environment overrides:
  OSCILON_LANGFUSE_DIR   Clone location (default: .langfuse)
  OSCILON_LANGFUSE_REPO  Git URL (default: https://github.com/langfuse/langfuse.git)
  OSCILON_LANGFUSE_URL   UI URL printed after start (default: http://localhost:3000)
EOF
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing required command: $1" >&2
    exit 1
  fi
}

ensure_clone() {
  if [[ -d "$LANGFUSE_DIR/.git" ]]; then
    echo "Using existing Langfuse checkout: $LANGFUSE_DIR"
    return
  fi

  if [[ -e "$LANGFUSE_DIR" ]]; then
    echo "Path exists but is not a git checkout: $LANGFUSE_DIR" >&2
    exit 1
  fi

  echo "Cloning Langfuse into $LANGFUSE_DIR"
  git clone --depth=1 "$LANGFUSE_REPO" "$LANGFUSE_DIR"
}

compose() {
  docker compose -f "$LANGFUSE_DIR/docker-compose.yml" "$@"
}

cmd_up() {
  require_cmd git
  require_cmd docker
  if ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose is required (docker compose)." >&2
    exit 1
  fi

  ensure_clone
  echo "Starting Langfuse stack (images pull from Docker Hub on first run)..."
  compose up -d

  cat <<EOF

Langfuse is starting.
UI: $LANGFUSE_URL

Next steps:
  1. Open the UI and create an account/project.
  2. Copy the project API keys.
  3. Add them to Oscilon .env:

OSCILON_LANGFUSE_PUBLIC_KEY=pk-lf-...
OSCILON_LANGFUSE_SECRET_KEY=sk-lf-...
OSCILON_LANGFUSE_BASE_URL=$LANGFUSE_URL

Check status with: scripts/start-langfuse.sh status
EOF
}

cmd_down() {
  require_cmd docker
  if [[ ! -f "$LANGFUSE_DIR/docker-compose.yml" ]]; then
    echo "Langfuse is not installed (no checkout at $LANGFUSE_DIR)."
    return 0
  fi
  compose down
  echo "Langfuse stack stopped."
}

cmd_status() {
  require_cmd docker
  if [[ ! -f "$LANGFUSE_DIR/docker-compose.yml" ]]; then
    echo "No Langfuse checkout found at $LANGFUSE_DIR" >&2
    exit 1
  fi
  compose ps
}

main() {
  local action="${1:-up}"
  case "$action" in
    up) cmd_up ;;
    down) cmd_down ;;
    status) cmd_status ;;
    -h|--help|help) usage ;;
    *)
      echo "Unknown command: $action" >&2
      usage >&2
      exit 1
      ;;
  esac
}

main "$@"
