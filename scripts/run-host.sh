#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo_root"

if [[ ! -f .env ]]; then
  echo "Missing .env. Run ./scripts/setup-host.sh dashboard.example.com first." >&2
  exit 1
fi
if [[ ! -x .venv/bin/uvicorn ]]; then
  echo "Dependencies are missing; running uv sync." >&2
  uv sync --frozen --no-dev
fi

# This is idempotent and only imports data when the database tables are empty.
uv run python scripts/bootstrap_database.py

exec .venv/bin/uvicorn app.main:app \
  --host 127.0.0.1 \
  --port 8000 \
  --no-server-header \
  --proxy-headers \
  --forwarded-allow-ips 127.0.0.1
