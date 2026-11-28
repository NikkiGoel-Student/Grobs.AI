#!/bin/sh
set -e

# Apply database migrations before starting the API.
# Set RUN_MIGRATIONS=0 for processes that must not migrate (e.g. Celery workers,
# or extra API replicas when migrations run as a separate release step).
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    echo "Running database migrations..."
    alembic upgrade head
fi

exec "$@"
