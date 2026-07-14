#!/usr/bin/env bash
set -euo pipefail

APP=${APP:-/srv/employee360}

cd "$APP"

sed -i 's|^DB_HOST=.*|DB_HOST=127.0.0.1|' .env
sed -i 's|^DB_SSLMODE=.*|DB_SSLMODE=disable|' .env
sed -i 's|^DB_SSLROOTCERT=.*|DB_SSLROOTCERT=|' .env

backend/venv/bin/python backend/manage.py check

grep -E '^(DB_HOST|DB_PORT|DB_NAME|DB_USER|DB_SSLMODE|DB_SSLROOTCERT)=' .env
echo LOCAL_POSTGRES_CONFIRMED
