#!/usr/bin/env bash
# Starts the local PostgreSQL + PostGIS server for development.
#
# This Coder sandbox resets everything outside the home directory between
# sessions, so the PostgreSQL *binaries* (installed via apt) disappear, but
# the actual database *data* at ~/pgdata survives (it's under $HOME). This
# script reinstalls the binaries if needed and starts the server against
# that persistent data directory.
set -euo pipefail

PGBIN=/usr/lib/postgresql/18/bin
PGDATA="$HOME/pgdata"

if [ ! -x "$PGBIN/pg_ctl" ]; then
  echo "PostgreSQL binaries missing, installing..."
  sudo apt-get install -y postgresql postgresql-postgis
fi

if "$PGBIN/pg_ctl" -D "$PGDATA" status > /dev/null 2>&1; then
  echo "PostgreSQL is already running."
else
  "$PGBIN/pg_ctl" -D "$PGDATA" -l "$PGDATA/logfile" \
    -o "-p 5432 -c unix_socket_directories=$PGDATA" start
fi
