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
    """Convert an audio file using FFmpeg."""
    # Validate output_format against allowlist to prevent path traversal / arbitrary extensions
    if not is_safe_output_format(output_format):
        return {"status": "failed", "error": f"Invalid output format: {output_format}. Allowed: mp3, wav, ogg, flac, m4a, aac, opus"}
    if not is_safe_job_id(job_id):
        return {"status": "failed", "error": "Invalid job id"}

    from datetime import datetime
    from pathlib import Path

    upload_dir = Path(settings.local_storage_path) / "audio_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    input_file = Path(input_path)
    output_path = upload_dir / f"{job_id}.{output_format}"

    # Get DB session
    db = get_sync_session()

    try:
        job = db.query(Job).get(job_id)
        if job is None:
            return {"status": "failed", "error": "Job not found"}

        # Update job status to processing
        job = db.query(Job).get(job_id)
        if job:
            job.status = "processing"
            job.ended_at = None
            for task in job.tasks:
                task.status = "processing"
                task.ended_at = None
            db.commit()

        # Run FFmpeg conversion
        result = subprocess.run(
            ["ffmpeg", "-y", "-i", str(input_file), str(output_path)],
            capture_output=True,
            timeout=300,
        )

        if result.returncode != 0:
            error_msg = result.stderr.decode()[:500] if result.stderr else "Unknown error"
            job = db.query(Job).get(job_id)
            if job:
                job.status = "error"
                job.ended_at = datetime.utcnow()
                for t in job.tasks:
                    t.status = "error"
                    t.ended_at = datetime.utcnow()
                    t.message = error_msg
                db.commit()
            return {"status": "failed", "error": error_msg}

        if not output_path.exists():
            error_msg = "Output file was not created"
            job = db.query(Job).get(job_id)
            if job:
                job.status = "error"
                job.ended_at = datetime.utcnow()
                for t in job.tasks:
                    t.status = "error"
                    t.ended_at = datetime.utcnow()
                    t.message = error_msg
                db.commit()
            return {"status": "failed", "error": error_msg}

        # Update to finished
        job = db.query(Job).get(job_id)
        if job:
            job.status = "finished"
            job.ended_at = datetime.utcnow()
            for t in job.tasks:
                t.status = "completed"
                t.ended_at = datetime.utcnow()
            db.commit()

        return {
            "status": "completed",
            "output_path": str(output_path),
            "size": output_path.stat().st_size,
        }

    except subprocess.TimeoutExpired:
        error_msg = "Conversion timed out"
        job = db.query(Job).get(job_id)
        if job:
            job.status = "error"
            job.ended_at = datetime.utcnow()
            for t in job.tasks:
                t.status = "error"
                t.ended_at = datetime.utcnow()
                t.message = error_msg
            db.commit()
        return {"status": "failed", "error": error_msg}

    except Exception as e:
        error_msg = str(e)
        job = db.query(Job).get(job_id)
        if job:
            job.status = "error"
            job.ended_at = datetime.utcnow()
            for t in job.tasks:
                t.status = "error"
                t.ended_at = datetime.utcnow()
                t.message = error_msg
            db.commit()
        return {"status": "failed", "error": error_msg}

    finally:
        db.close()


@shared_task(name="app.workers.tasks.cleanup_expired_files")
def cleanup_expired_files() -> dict:
    """Remove expired converted files based on retention policy and update DB."""
    upload_dir = Path(settings.local_storage_path) / "audio_uploads"
    if not upload_dir.exists():
        return {"deleted": 0}

    cutoff = datetime.utcnow() - timedelta(hours=settings.default_file_retention_hours)
    deleted_count = 0
    db = get_sync_session()

    try:
        for f in upload_dir.iterdir():
            if f.is_file():
                # Check file age
                mtime = datetime.utcfromtimestamp(f.stat().st_mtime)
                if mtime < cutoff:
                    try:
                        # Extract job_id from filename if possible (job_id.ext or job_id.input_ext)
                        filename = f.name
                        job_id_part = filename.split('.')[0]

                        # Try to find the job and mark tasks as expired
                        job = db.query(Job).get(job_id_part)
                        if job:
                            for task in job.tasks:
                                if task.status == "completed" or task.status == "finished":
                                    task.status = "expired"
                            db.commit()

                        f.unlink()
                        deleted_count += 1
                    except Exception:
                        db.rollback()
                        pass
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
