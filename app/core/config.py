"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_secret_key: str = "change-me"
    app_base_url: str = "http://localhost:8000"
    web_ui_enabled: bool = True
    public_registration_enabled: bool = False
    swagger_enabled: bool = True

    postgres_db: str = "audio_converter"
    postgres_user: str = "audio_converter"
    postgres_password: str = "change-me"
    database_url: str = "postgresql+asyncpg://audio_converter:change-me@postgres:5432/audio_converter"

    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"

    worker_concurrency: int = 2
    worker_max_tasks_per_child: int = 50
    max_retries: int = 3
    queue_max_pending: int = 100
    max_concurrent_jobs: int = 5

    max_upload_size_mb: int = 100
    max_audio_duration_seconds: int = 3600

    storage_backend: str = "local"
    local_storage_path: str = "/data"

    default_file_retention_hours: int = 12
    temp_file_retention_hours: int = 12
    failed_file_retention_hours: int = 12
    cleanup_interval_minutes: int = 15
    job_history_retention_days: int = 90

    api_compatibility_mode: str = "cloudconvert_v2"
    api_base_path: str = "/v2"

    bootstrap_admin_enabled: bool = False
    admin_email: str = "admin@example.com"
    admin_password: str | None = None


settings = Settings()
