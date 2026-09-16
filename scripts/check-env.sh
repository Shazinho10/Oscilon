#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"
MODE="${1:-strict}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing .env — copy .env.example and fill in values." >&2
  exit 1
fi

missing=()
while IFS= read -r key; do
  missing+=("$key")
done < <(
  python3 - "$ENV_FILE" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
values: dict[str, str] = {}
for raw in path.read_text(encoding="utf-8").splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    key, sep, value = line.partition("=")
    if not sep:
        continue
    values[key.strip()] = value.strip().strip('"').strip("'")

required = [
    "OSCILON_LANGFUSE_PUBLIC_KEY",
    "OSCILON_LANGFUSE_SECRET_KEY",
]
for key in required:
    if not values.get(key):
        print(key)
PY
)

if ((${#missing[@]} > 0)); then
  if [[ "$MODE" == "--warn" ]]; then
    cat >&2 <<'EOF'
Warning: Langfuse API keys are not set in .env yet.
Langfuse UI: http://localhost:3000 → Project Settings → API Keys

Add the keys to .env before running Oscilon.

EOF
    exit 0
  fi

  cat >&2 <<'EOF'
Langfuse is required. Your .env is missing:

EOF
  printf '  - %s\n' "${missing[@]}" >&2
  cat >&2 <<'EOF'

Next steps:
  1. Run: make langfuse-up   (or ./scripts/start-langfuse.sh)
  2. Open http://localhost:3000 → Project Settings → API Keys
  3. Copy pk-lf-... and sk-lf-... into .env
  4. Run Oscilon from the CLI

EOF
  exit 1
fi

echo "Environment check passed."
