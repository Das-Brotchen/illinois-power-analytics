#!/bin/bash
set -e

echo "Starting CyberGIS Dashboard..."
echo ""

# Start the database in the background with output capture
echo "📦 Starting database..."
bash ./scripts/start-db.sh > /tmp/db-startup.log 2>&1 &
DB_PID=$!

# Wait for the database to actually be ready (up to 30 seconds)
echo "⏳ Waiting for database to be ready..."
for i in {1..30}; do
  if pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    echo "✅ Database ready"
    break
  fi
  if [ $i -eq 30 ]; then
    echo "❌ Database failed to start"
    echo "📋 Database startup log:"
    cat /tmp/db-startup.log
    exit 1
  fi
  sleep 1
done

# Start the dev server
echo "🚀 Starting dev server..."
echo ""
uv run uvicorn app.main:app --reload

# Clean up database process on exit
trap "kill $DB_PID 2>/dev/null || true" EXIT
