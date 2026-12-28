#!/bin/bash
set -e

echo "Applying database migrations..."
attempt=1
while ! alembic upgrade head; do
    if [ "$attempt" -ge 30 ]; then
        echo "Database migration failed after $attempt attempts" >&2
        exit 1
    fi
    attempt=$((attempt + 1))
    sleep 2
done

echo "Checking initial administrator..."
python -m app.database.bootstrap

if [ "${SSL_ENABLED}" = "true" ]; then
    echo "Starting with SSL enabled"
    uvicorn app.main:app \
        --host 0.0.0.0 \
        --port 8000 \
        --ssl-keyfile "${SSL_KEY_PATH:-/certs/key.pem}" \
        --ssl-certfile "${SSL_CERT_PATH:-/certs/cert.pem}"
else
    echo "Starting without SSL"
    uvicorn app.main:app --host 0.0.0.0 --port 8000
fi
