# FFmpeg API

CloudConvert v2-compatible audio conversion API with web management interface.

## Table of Contents

- [Features](#features)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Web Interface](#web-interface)
- [API Authentication](#api-authentication)
- [API Endpoints](#api-endpoints)
- [Conversion Examples with curl](#conversion-examples-with-curl)
- [Supported Formats](#supported-formats)
- [Environment Variables](#environment-variables)
- [Troubleshooting](#troubleshooting)

## Features

- **Audio conversion** powered by FFmpeg (mp3, wav, ogg, flac, m4a, aac, opus)
- **CloudConvert v2-compatible** API (`/v2/jobs`, `/v2/convert`, `/v2/upload`)
- **Web management interface** with Bootstrap 5 (projects, API keys, jobs, stats)
- **Multi-user** support with admin/user roles
- **API key management** linked to projects
- **Server health monitoring** (admin only)
- **Docker Compose** ready deployment

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/)
- **OR** Python 3.11+ with PostgreSQL 16 and Redis 7 installed locally

## Installation

### Using Docker Compose (recommended)

1. **Clone the repository:**

   ```bash
   cd convertisseur
   ```

2. **Copy the environment file:**

   ```bash
   cp .env.example .env
   ```

3. **Edit `.env`** and set secure values (at minimum change `POSTGRES_PASSWORD` and `APP_SECRET_KEY`).

4. **Build and start all services:**

   ```bash
   docker compose up -d --build
   ```

5. **Verify the services are running:**

   ```bash
   docker compose ps
   ```

6. **Check health:**

   ```bash
   curl http://localhost:8000/health
   ```

### Manual Installation (without Docker)

1. **Install system dependencies:**

   ```bash
   # Ubuntu/Debian
   sudo apt-get update
   sudo apt-get install -y python3.11 python3-pip ffmpeg postgresql redis-server
   ```

2. **Create the database:**

   ```bash
   sudo -u postgres psql -c "CREATE DATABASE audio_converter;"
   sudo -u postgres psql -c "CREATE USER audio_converter WITH PASSWORD 'change-me';"
   sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE audio_converter TO audio_converter;"
   ```

3. **Install Python dependencies:**

   ```bash
   pip install -r requirements.txt
   ```

4. **Set environment variables:**

   ```bash
   export DATABASE_URL="postgresql+asyncpg://audio_converter:change-me@localhost:5432/audio_converter"
   export REDIS_URL="redis://localhost:6379/0"
   export CELERY_BROKER_URL="redis://localhost:6379/1"
   export CELERY_RESULT_BACKEND="redis://localhost:6379/2"
   ```

5. **Run database migrations:**

   ```bash
   alembic upgrade head
   ```

6. **Start the services:**

   ```bash
   # API server
   uvicorn app.main:app --host 0.0.0.0 --port 8000

   # Celery worker (separate terminal)
   celery -A app.workers.celery_app worker --loglevel=info

   # Celery beat scheduler (separate terminal)
   celery -A app.workers.celery_app beat --loglevel=info
   ```

## Configuration

Copy `.env.example` to `.env` and adjust the values. Key settings:

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `development` | Set to `production` to enable authentication |
| `APP_SECRET_KEY` | `change-me` | Secret key for sessions |
| `APP_BASE_URL` | `http://localhost:8000` | Public base URL of the API |
| `DATABASE_URL` | `postgresql+asyncpg://...` | PostgreSQL connection string |
| `REDIS_URL` | `redis://redis:6379/0` | Redis connection string |
| `MAX_UPLOAD_SIZE_MB` | `100` | Maximum upload file size in MB |
| `MAX_AUDIO_DURATION_SECONDS` | `3600` | Maximum audio duration in seconds |
| `SWAGGER_ENABLED` | `true` | Enable Swagger UI at `/docs` |
| `WEB_UI_ENABLED` | `true` | Enable web management interface |

## Running the Application

After starting with Docker Compose:

- **API base URL:** http://localhost:8000
- **Swagger UI:** http://localhost:8000/docs
- **Web interface:** http://localhost:8000/web
- **Health check:** http://localhost:8000/health

## Web Interface

Access the web interface at http://localhost:8000/web

**Default credentials:**
- Email: `admin@example.com`
- Password: `password`

**Features:**
- **Dashboard** — statistics (projects, API keys, jobs, finished, errors)
- **Projects** — create, list, view, edit, delete projects
- **API Keys** — create (linked to a project), copy, revoke
- **Jobs** — list, view details, purge all
- **Profile** — view account info, change password
- **Users** — admin only: list and create users
- **Server Health** — admin only: CPU, memory, disk, uptime

## API Authentication

In **development mode** (`APP_ENV=development`), authentication is skipped and API endpoints are accessible without a token.

In **production mode** (`APP_ENV=production`), you must provide a Bearer token:

```bash
curl -H "Authorization: Bearer YOUR_API_TOKEN" http://localhost:8000/v2/jobs
```

To get an API token:
1. Log in to the web interface at `/web`
2. Go to **Clés API** (API Keys)
3. Create a new key linked to a project
4. Copy the token (shown only once)

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/v2/convert` | Convert an audio file directly |
| `GET` | `/v2/convert/{job_id}/download` | Download converted file |
| `POST` | `/v2/jobs` | Create a conversion job (CloudConvert style) |
| `GET` | `/v2/jobs` | List jobs |
| `GET` | `/v2/jobs/{job_id}` | Get job details |
| `DELETE` | `/v2/jobs/{job_id}` | Delete a job |
| `POST` | `/v2/upload/{job_id}` | Upload file for a job |
| `GET` | `/v2/tasks/{task_id}` | Get task details |

## Conversion Examples with curl

### 1. Direct conversion (simplest method)

Convert a WAV file to MP3:

```bash
curl -X POST http://localhost:8000/v2/convert \
  -F "file=@input.wav" \
  -F "output_format=mp3" \
  -o output.mp3
```

Convert an MP3 file to WAV:

```bash
curl -X POST http://localhost:8000/v2/convert \
  -F "file=@input.mp3" \
  -F "output_format=wav" \
  -o output.wav
```

Convert to FLAC:

```bash
curl -X POST http://localhost:8000/v2/convert \
  -F "file=@input.mp3" \
  -F "output_format=flac" \
  -o output.flac
```

### 2. Convert and download in two steps

**Step 1:** Upload and convert (returns job_id):

```bash
curl -X POST http://localhost:8000/v2/convert \
  -F "file=@input.wav" \
  -F "output_format=mp3"
```

Response:
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "input_file": "input.wav",
  "output_file": "550e8400-e29b-41d4-a716-446655440000.mp3",
  "output_format": "mp3",
  "status": "completed"
}
```

**Step 2:** Download the converted file:

```bash
curl -o output.mp3 "http://localhost:8000/v2/convert/550e8400-e29b-41d4-a716-446655440000/download?output_format=mp3"
```

### 3. CloudConvert v2-style job workflow

**Step 1:** Create a job:

```bash
curl -X POST http://localhost:8000/v2/jobs \
  -F "output_format=mp3" \
  -F "input_format=wav"
```

**Step 2:** Upload the file:

```bash
curl -X POST http://localhost:8000/v2/upload/JOB_ID_HERE \
  -F "file=@input.wav" \
  -F "output_format=mp3" \
  -F "input_format=wav"
```

### 4. Using an API token (production mode)

```bash
TOKEN="your-api-token-here"

curl -X POST http://localhost:8000/v2/convert \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@input.wav" \
  -F "output_format=mp3" \
  -o output.mp3
```

### 5. Batch conversion script

Convert all WAV files in a directory to MP3:

```bash
#!/bin/bash
for f in *.wav; do
  echo "Converting $f..."
  curl -s -X POST http://localhost:8000/v2/convert \
    -F "file=@$f" \
    -F "output_format=mp3" \
    -o "${f%.wav}.mp3"
done
echo "Done!"
```

## Supported Formats

**Input formats:** mp3, wav, ogg, flac, m4a, aac, wma, opus

**Output formats:** mp3, wav, ogg, flac, m4a, aac, opus

## Environment Variables

See `.env.example` for the full list. Key variables:

```bash
# Application
APP_ENV=development                    # development | production
APP_SECRET_KEY=change-me               # Change in production
APP_BASE_URL=http://localhost:8000

# Database
DATABASE_URL=postgresql+asyncpg://audio_converter:change-me@postgres:5432/audio_converter

# Redis
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

# Limits
MAX_UPLOAD_SIZE_MB=100
MAX_AUDIO_DURATION_SECONDS=3600

# Storage
STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=/data
```

## Troubleshooting

### Services won't start

```bash
# Check Docker logs
docker compose logs -f

# Check specific service
docker compose logs -f api
docker compose logs -f worker
```

### Database connection errors

Ensure PostgreSQL is running and the credentials in `.env` match:

```bash
docker compose exec postgres psql -U audio_converter -d audio_converter -c "\dt"
```

### FFmpeg not found

The Docker image includes FFmpeg. For manual installs:

```bash
which ffmpeg
ffmpeg -version
```

### File conversion fails

Check the API logs for FFmpeg errors:

```bash
docker compose logs -f api
```

### Reset everything

```bash
docker compose down -v
docker compose up -d --build
```

> **Warning:** This deletes all data (database, files, Redis).

## License

This project is provided as-is. See the specification document `cahier-des-charges-audio-converter-cloudconvert-compatible-v1.3.md` for details.# CI Trigger - sam. 26 déc. 2026 19:33:11 CET
