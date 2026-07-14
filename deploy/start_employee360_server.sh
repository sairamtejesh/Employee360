#!/usr/bin/env bash
set -euo pipefail

APP=${APP:-/srv/employee360}
POSTGRES_ROOT="$APP/postgres-local"
POSTGRES_BIN="$POSTGRES_ROOT/binroot/usr/lib/postgresql/16/bin"
REDIS_ROOT="$APP/redis-local"
export PATH="$REDIS_ROOT/usr/bin:$PATH"
export LD_LIBRARY_PATH="$REDIS_ROOT/usr/lib/x86_64-linux-gnu:$POSTGRES_ROOT/binroot/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

if [ -x "$POSTGRES_BIN/pg_ctl" ]; then
  mkdir -p "$POSTGRES_ROOT/run"
  if ! "$POSTGRES_BIN/pg_ctl" -D "$POSTGRES_ROOT/data" status >/dev/null 2>&1; then
    "$POSTGRES_BIN/pg_ctl" \
      -D "$POSTGRES_ROOT/data" \
      -l "$POSTGRES_ROOT/postgresql.log" \
      -o "-h 127.0.0.1 -p 5432 -k $POSTGRES_ROOT/run" \
      start
  fi
else
  echo "Bundled PostgreSQL not found at $POSTGRES_BIN; using configured database."
fi

cd "$APP/backend"

stop_processes() {
  local pattern="$1"
  local pids

  pids="$(pgrep -f "$pattern" || true)"
  if [ -z "$pids" ]; then
    return 0
  fi

  pkill -f "$pattern" || true
  for _ in 1 2 3 4 5; do
    sleep 1
    pids="$(pgrep -f "$pattern" || true)"
    if [ -z "$pids" ]; then
      return 0
    fi
  done

  kill -9 $pids || true
}

stop_processes "daphne.*127.0.0.1.*8004.*office_work_tracker.asgi:application"
stop_processes "daphne.*127.0.0.1.*3004.*portal_front_asgi:application"
stop_processes "celery.*-A office_work_tracker worker"
stop_processes "celery.*-A office_work_tracker beat"

nohup "$APP/backend/venv/bin/daphne" -b 127.0.0.1 -p 8004 office_work_tracker.asgi:application > "$APP/backend-8004.log" 2>&1 &
PYTHONPATH="$APP:$APP/backend" SPA_ROOT="$APP/frontend/dist" nohup "$APP/backend/venv/bin/daphne" -b 127.0.0.1 -p 3004 portal_front_asgi:application > "$APP/frontend-3004.log" 2>&1 &

mkdir -p "$APP/redis-data"

redis_ready() {
  if command -v redis-cli >/dev/null 2>&1; then
    redis-cli -p 6384 ping >/dev/null 2>&1
    return $?
  fi
  "$APP/backend/venv/bin/python" -c 'import redis; redis.Redis(host="127.0.0.1", port=6384, db=0, socket_connect_timeout=2).ping()' >/dev/null 2>&1
}

if redis_ready; then
  :
elif command -v redis-server >/dev/null 2>&1; then
    nohup redis-server --bind 127.0.0.1 --port 6384 --dir "$APP/redis-data" --appendonly yes > "$APP/redis-6384.log" 2>&1 &
    sleep 1
fi

if redis_ready; then
  nohup "$APP/backend/venv/bin/celery" -A office_work_tracker worker -l INFO --concurrency=2 > "$APP/celery-worker.log" 2>&1 &
  nohup "$APP/backend/venv/bin/celery" -A office_work_tracker beat -l INFO --schedule "$APP/backend/celerybeat-schedule" > "$APP/celery-beat.log" 2>&1 &
else
  echo "Redis is not reachable on 127.0.0.1:6384; Celery worker and beat were not started."
fi
