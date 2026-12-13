#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$repo_root"

if [[ "$#" -ne 1 ]]; then
  echo "Usage: $0 dashboard.example.com" >&2
  exit 2
fi
public_host="$1"
if [[ ! "$public_host" =~ ^[A-Za-z0-9.*,-]+$ ]]; then
  echo "Hostname must not contain a URL scheme, slash, port, or whitespace." >&2
  exit 2
fi

for command in uv openssl psql pg_isready; do
  if ! command -v "$command" >/dev/null 2>&1; then
    echo "Missing required command: $command" >&2
    exit 1
  fi
done

if ! pg_isready -h localhost -p 5432 >/dev/null 2>&1; then
  echo "PostgreSQL is not accepting connections on localhost:5432." >&2
  exit 1
fi

as_postgres() {
  if [[ "$(id -u)" -eq 0 ]]; then
    if ! command -v runuser >/dev/null 2>&1; then
      echo "runuser is required when this script is run as root." >&2
      return 1
    fi
    runuser -u postgres -- "$@"
  else
    if ! command -v sudo >/dev/null 2>&1; then
      echo "sudo is required to configure PostgreSQL." >&2
      return 1
    fi
    sudo -u postgres "$@"
  fi
}

database_name="cybergis"
database_user="cybergis"
database_password="$(openssl rand -hex 32)"

as_postgres psql --set=ON_ERROR_STOP=1 <<SQL
SELECT 'CREATE ROLE $database_user LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$database_user')
\gexec
ALTER ROLE $database_user WITH LOGIN PASSWORD '$database_password';
SELECT 'CREATE DATABASE $database_name OWNER $database_user'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$database_name')
\gexec
ALTER DATABASE $database_name OWNER TO $database_user;
SQL

if ! as_postgres psql --set=ON_ERROR_STOP=1 --dbname "$database_name" \
  --command "CREATE EXTENSION IF NOT EXISTS postgis"; then
  echo "PostGIS is unavailable. Install the PostgreSQL PostGIS package and retry." >&2
  exit 1
fi

if [[ -f .env ]]; then
  backup=".env.backup.$(date -u +%Y%m%dT%H%M%SZ)"
  cp -p .env "$backup"
  echo "Backed up the existing .env to $backup"
fi

umask 077
{
  echo "DATABASE_URL=postgresql+psycopg2://$database_user:$database_password@localhost:5432/$database_name"
  echo "POSTGRES_USER=$database_user"
  echo "POSTGRES_PASSWORD=$database_password"
  echo "POSTGRES_DB=$database_name"
  echo "ALLOWED_HOSTS=$public_host,localhost,127.0.0.1"
  echo "ENABLE_API_DOCS=false"
  echo "ENABLE_HSTS=true"
  echo "GEE_PROJECT_ID="
} > .env

uv sync --frozen --no-dev
uv run python scripts/bootstrap_database.py

echo
echo "Host setup complete."
echo "Start the application with: ./scripts/run-host.sh"
echo "Point cloudflared at: http://127.0.0.1:8000"
