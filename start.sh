#!/bin/bash
set -e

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