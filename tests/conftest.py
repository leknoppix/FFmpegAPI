"""Deterministic test environment, loaded before application imports."""

import os


# The application reads its settings at import time.  Tests must never use the
# developer's .env, a real database, or a real Redis instance.
os.environ["APP_ENV"] = "development"
os.environ["APP_SECRET_KEY"] = "test-secret-key"
os.environ["APP_BASE_URL"] = "http://testserver"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost:5432/test"
os.environ["REDIS_URL"] = "redis://localhost:6379/15"
os.environ["CELERY_BROKER_URL"] = "redis://localhost:6379/15"
os.environ["CELERY_RESULT_BACKEND"] = "redis://localhost:6379/15"
os.environ["LOCAL_STORAGE_PATH"] = "/tmp/convertisseur-tests"
os.environ["SWAGGER_ENABLED"] = "true"
os.environ["WEB_UI_ENABLED"] = "true"
