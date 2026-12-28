import ipaddress
import os
import re
import socket
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from celery import shared_task
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.models import Job, Task

# Synchronous engine for Celery tasks
sync_engine = create_engine(settings.database_url.replace("postgresql+asyncpg", "postgresql+psycopg2"))
SyncSessionLocal = sessionmaker(bind=sync_engine)


def _is_private_ip(host: str) -> bool:
    """Return True if the host resolves to a private/internal IP address."""
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        # Not a literal IP; try resolving via DNS.
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            return False
        for info in infos:
            raw = info[4][0]
            try:
                if ipaddress.ip_address(raw).is_private:
                    return True
            except ValueError:
                continue
        return False
    return addr.is_private


def is_valid_webhook_url(url: str) -> bool:
    """Validate a webhook URL: http/https scheme and no private/internal targets."""
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        parts = urlsplit(url.strip())
    except (ValueError, AttributeError):
        return False
    if parts.scheme not in ("http", "https"):
        return False
    if parts.username is not None or parts.password is not None:
        return False
    host = parts.hostname
    if not host:
        return False
    # Block obvious IP-literal hosts pointing at private ranges
    if _is_private_ip(host):
        return False
    # Block IPv6 literals too (they may be in private ranges; ip_address check handles)
    try:
        addr = ipaddress.ip_address(host)
        if addr.is_private or addr.is_loopback or addr.is_link_local:
            return False
    except ValueError:
        pass
    # Hostnames must look like a standard domain name (no traversal or weird chars)
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", host) or len(host) > 253:
        return False
    # Basic sanity: no whitespace or control characters anywhere in the URL
    if any(ord(c) < 32 for c in url):
        return False
    return True


def is_safe_output_format(output_format: str) -> bool:
    """Check output_format against the allowlist (prevents path traversal / arbitrary extension creation)."""
    if not isinstance(output_format, str):
        return False
    # Normalize: strip a single leading dot, require the result to match the allowlist exactly
    fmt = output_format[1:] if output_format.startswith(".") else output_format
    return fmt in ALLOWED_OUTPUT_FORMATS


def is_safe_job_id(job_id: str) -> bool:
    """Validate job_id used to build output filenames."""
    if not isinstance(job_id, str) or not job_id:
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_\-]+", job_id))

# Allowlist of safe output format extensions (no traversal / arbitrary extension creation)
ALLOWED_OUTPUT_FORMATS = {"mp3", "wav", "ogg", "flac", "m4a", "aac", "opus"}

# URL fragments that are always considered non-HTTP(S) or unsafe


def get_sync_session():
    return SyncSessionLocal()


@shared_task(name="app.workers.tasks.convert_audio_task")
def convert_audio_task(job_id: str, input_path: str, output_format: str) -> dict:
    """Convert all audio outputs declared by a job using FFmpeg."""
    if not is_safe_output_format(output_format):
        return {"status": "failed", "error": f"Invalid output format: {output_format}. Allowed: mp3, wav, ogg, flac, m4a, aac, opus"}
    if not is_safe_job_id(job_id):
        return {"status": "failed", "error": "Invalid job id"}

    from datetime import datetime
    from pathlib import Path
    from urllib.parse import quote

    upload_dir = Path(settings.local_storage_path) / "audio_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    input_file = Path(input_path)
    db = get_sync_session()
    job = None

    try:
        job = db.query(Job).get(job_id)
        if job is None:
            return {"status": "failed", "error": "Job not found"}

        def mark_error(message: str) -> dict:
            if job is not None:
                job.status = "error"
                job.ended_at = datetime.utcnow()
                for task in job.tasks:
                    task.status = "error"
                    task.ended_at = datetime.utcnow()
                    task.message = message
                db.commit()
            return {"status": "failed", "error": message}

        convert_tasks = [task for task in job.tasks if task.operation == "convert"]
        # Keep compatibility with jobs created without task rows (unit/legacy use).
        conversions = convert_tasks or [None]

        job.status = "processing"
        job.ended_at = None
        for task in job.tasks:
            if task.operation in {"convert", "export/url"}:
                task.status = "processing"
                task.ended_at = None
        db.commit()

        output_files = []
        output_paths = []
        for convert_task in conversions:
            fmt = (
                (convert_task.output_format if convert_task is not None else None)
                or output_format
                or "mp3"
            )
            if not is_safe_output_format(fmt):
                return mark_error(f"Invalid output format: {fmt}")

            output_path = upload_dir / f"{job_id}.{fmt}"
            if convert_task is not None:
                convert_task.status = "processing"
                convert_task.started_at = datetime.utcnow()
                convert_task.ended_at = None
                db.commit()

            result = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(input_file),
                    "-map",
                    "0:a:0",
                    "-vn",
                    str(output_path),
                ],
                capture_output=True,
                timeout=300,
            )
            if result.returncode != 0:
                error_msg = result.stderr.decode(errors="replace")[-2000:] if result.stderr else "Unknown error"
                return mark_error(error_msg)
            if not output_path.exists():
                return mark_error("Output file was not created")

            file_result = {
                "filename": output_path.name,
                "size": output_path.stat().st_size,
                "url": (
                    f"{settings.app_base_url.rstrip('/')}/v2/convert/{job_id}/download"
                    f"?output_format={quote(fmt, safe='')}"
                ),
            }
            output_files.append(file_result)
            output_paths.append(output_path)

            if convert_task is not None:
                convert_task.status = "completed"
                convert_task.ended_at = datetime.utcnow()
                for export_task in job.tasks:
                    if export_task.operation != "export/url":
                        continue
                    input_names = export_task.input_names or []
                    if isinstance(input_names, str):
                        input_names = [input_names]
                    aliases = {"m4a", "aac"} if fmt in {"m4a", "aac"} else {fmt}
                    export_name = (export_task.name or "").lower()
                    if convert_task.name in input_names or any(
                        alias in export_name for alias in aliases
                    ):
                        export_task.status = "completed"
                        export_task.ended_at = datetime.utcnow()
                        export_task.result = {"files": [file_result]}

        missing_exports = [
            task for task in job.tasks
            if task.operation == "export/url" and not task.result
        ]
        if missing_exports:
            return mark_error("Export task result missing")

        job.status = "finished"
        job.ended_at = datetime.utcnow()
        for task in job.tasks:
            task.status = "completed"
            task.ended_at = datetime.utcnow()
        db.commit()

        return {
            "status": "completed",
            "output_path": str(output_paths[-1]),
            "size": output_files[-1]["size"],
            "files": output_files,
        }

    except subprocess.TimeoutExpired:
        return mark_error("Conversion timed out")
    except Exception as e:
        return mark_error(str(e))
    finally:
        db.close()


@shared_task(name="app.workers.tasks.cleanup_expired_files")
def cleanup_expired_files() -> dict:
    """Remove expired converted files based on retention policy and update DB."""
    upload_dir = Path(settings.local_storage_path) / "audio_uploads"
    if not upload_dir.exists():
        return {"deleted": 0}

    deleted_count = 0
    db = get_sync_session()

    try:
        for f in upload_dir.iterdir():
            if not f.is_file():
                continue

            filename = f.name
            job_id_part = filename.split('.')[0]
            job = db.query(Job).get(job_id_part)
            is_temporary = ".input." in filename

            if is_temporary:
                retention_hours = settings.temp_file_retention_hours
            elif job is not None and job.status == "error":
                retention_hours = settings.failed_file_retention_hours
            else:
                retention_hours = settings.default_file_retention_hours

            cutoff = datetime.utcnow() - timedelta(hours=retention_hours)
            mtime = datetime.utcfromtimestamp(f.stat().st_mtime)
            if mtime >= cutoff:
                continue

            try:
                f.unlink()
                deleted_count += 1

                # Mark completed tasks as expired when their job is known.
                if job:
                    for task in job.tasks:
                        if task.status in {"completed", "finished"}:
                            task.status = "expired"
                    db.commit()
            except Exception:
                db.rollback()
        return {"deleted": deleted_count}
    finally:
        db.close()


@shared_task(name="app.workers.tasks.cleanup_old_jobs")
def cleanup_old_jobs() -> dict:
    """Remove old job history based on retention policy."""
    db = get_sync_session()
    try:
        cutoff = datetime.utcnow() - timedelta(days=settings.job_history_retention_days)
        old_jobs = db.query(Job).filter(Job.created_at < cutoff).all()
        for j in old_jobs:
            db.delete(j)
        db.commit()
        return {"deleted": len(old_jobs)}
    finally:
        db.close()


@shared_task(name="app.workers.tasks.send_webhook")
def send_webhook(job_id: str, webhook_url: str, payload: dict) -> dict:
    """Send a webhook notification for job completion/failed."""
    import httpx

    # Validate webhook_url against SSRF: scheme must be http/https and no private/internal targets
    if not is_valid_webhook_url(webhook_url):
        return {"status": "failed", "error": "Invalid or unsafe webhook URL"}

    try:
        response = httpx.post(
            webhook_url,
            json=payload,
            timeout=30,
            headers={"Content-Type": "application/json"},
        )
        return {
            "status": "sent",
            "status_code": response.status_code,
        }
    except Exception as e:
        return {
            "status": "failed",
            "error": str(e),
        }
