#!/bin/sh
set -eu

case "${MIGRATE_ON_START:-1}" in
  1)
    python manage.py migrate --noinput
    ;;
  0)
    echo "MIGRATE_ON_START=0; startup migration skipped by explicit configuration."
    ;;
  *)
    echo "MIGRATE_ON_START must be 1 or 0." >&2
    exit 64
    ;;
esac

port="${PORT:-10000}"
workers="${GUNICORN_WORKERS:-1}"
timeout="${GUNICORN_TIMEOUT:-60}"
case "$port" in *[!0-9]*|'') echo "PORT must be an integer." >&2; exit 64 ;; esac
case "$workers" in *[!0-9]*|'') echo "GUNICORN_WORKERS must be an integer." >&2; exit 64 ;; esac
case "$timeout" in *[!0-9]*|'') echo "GUNICORN_TIMEOUT must be an integer." >&2; exit 64 ;; esac
if [ "$port" -lt 1 ] || [ "$port" -gt 65535 ] || [ "$workers" -lt 1 ] || [ "$workers" -gt 4 ] || [ "$timeout" -lt 1 ]; then
  echo "PORT, GUNICORN_WORKERS, or GUNICORN_TIMEOUT is outside its allowed range." >&2
  exit 64
fi

exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${port}" \
  --workers "$workers" \
  --timeout "$timeout" \
  --access-logfile - \
  --error-logfile -
