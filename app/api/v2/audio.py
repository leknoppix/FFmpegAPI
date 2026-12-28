"""v2 Audio conversion endpoints – CloudConvert-compatible."""

from fastapi import APIRouter, Depends, HTTPException, status, Request, UploadFile, File, Form, Query
from fastapi.responses import FileResponse
from typing import Any, Dict, Optional
import uuid
from pathlib import Path

from datetime import datetime
from app.core.config import settings
from app.database.session import get_async_session
from app.core.auth import get_current_user_dep as get_auth_dependency
from app.models import Job, Task, User
from app.schemas.job import JobCreate
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

router = APIRouter(tags=["v2 Audio"])

# Supported audio formats
SUPPORTED_INPUT = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus"}
SUPPORTED_OUTPUT = {"mp3", "wav", "ogg", "flac", "m4a", "aac", "opus"}


@router.post("/convert", status_code=201, response_model=Dict[str, Any])
async def convert_audio(
    request: Request,
    file: UploadFile = File(...),
    output_format: str = Form("mp3"),
    db: AsyncSession = Depends(get_async_session),
):
    """Convert an audio file to the specified format using FFmpeg (CloudConvert v2 compatible)."""
    if output_format not in SUPPORTED_OUTPUT:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported output format: {output_format}",
        )

    input_ext = Path(file.filename or "").suffix.lower()
    if input_ext not in SUPPORTED_INPUT:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported input format: {input_ext}",
        )

    # Create job with tasks via CloudConvert-compatible endpoint
    job_create = JobCreate(
        tasks={
            "import-audio": {
                "operation": "import/upload"
            },
            f"convert-{input_ext.lstrip('.')}-to-{output_format}": {
                "operation": "convert",
                "input": "import-audio",
                "input_format": input_ext.lstrip("."),
                "output_format": output_format,
            },
            f"export-{output_format}": {
                "operation": "export/url",
                "input": f"convert-{input_ext.lstrip('.')}-to-{output_format}",
            }
        },
        tag=request.cookies.get("username")
    )

    from app.api.v2.jobs import create_job as create_job_endpoint
    result = await create_job_endpoint(request, job_create, db)
    data = result.get("data", {})

    # Override job_id from upload
    job_id = data.get("id", str(uuid.uuid4()))

    # Find the import task and set up file upload
    upload_task = None
    for task in data.get("tasks", []):
        if task.get("operation") == "import/upload":
            upload_task = task
            break

    if upload_task and upload_task.get("status") == "waiting":
        # The job already has the import task waiting for upload
        # Now we'll upload the file
        upload_dir = Path(settings.local_storage_path) / "audio_uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        input_path = upload_dir / f"{job_id}.input{input_ext}"
        output_path = upload_dir / f"{job_id}.{output_format}"

        with open(input_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # Update import task status to processing
        stmt = select(Task).where(Task.id == upload_task["id"])
        task_result = await db.execute(stmt)
        task = task_result.scalar_one_or_none()

        if task:
            task.status = "processing"
            task.ended_at = None
            await db.commit()

        # Now start the Celery conversion directly
        from app.workers.tasks import convert_audio_task
        celery_result = convert_audio_task.delay(job_id, str(input_path), output_format)

        # Update convert task status in DB
        for task_dict in data.get("tasks", []):
            if task_dict.get("operation") == "convert":
                stmt = select(Task).where(Task.id == task_dict["id"])
                task_result = await db.execute(stmt)
                task = task_result.scalar_one_or_none()
                if task:
                    task.status = "processing"
                    task.started_at = None
                break
        await db.commit()

        return {
            "job_id": job_id,
            "input_file": file.filename,
            "output_file": f"{job_id}.{output_format}",
            "output_format": output_format,
            "status": "processing",
            "celery_task_id": celery_result.id,
            "tasks": data.get("tasks", []),
        }
    else:
        # Fallback: create job manually
        upload_dir = Path(settings.local_storage_path) / "audio_uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        input_path = upload_dir / f"{job_id}.input{input_ext}"
        output_path = upload_dir / f"{job_id}.{output_format}"

        with open(input_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # Create jobs and tasks in DB
        job = Job(
            id=job_id,
            status="processing",
            created_at=datetime.utcnow(),
        )
        db.add(job)

        task1 = Task(
            id=str(uuid.uuid4()),
            name="import-audio",
            operation="import/upload",
            status="processing",
            input_format=input_ext.lstrip("."),
            job_id=job_id,
        )
        task2 = Task(
            id=str(uuid.uuid4()),
            name=f"convert-{input_ext.lstrip('.')}-to-{output_format}",
            operation="convert",
            status="processing",
            input_format=input_ext.lstrip("."),
            output_format=output_format,
            job_id=job_id,
        )
        task3 = Task(
            id=str(uuid.uuid4()),
            name=f"export-{output_format}",
            operation="export/url",
            status="pending",
            output_format=output_format,
            job_id=job_id,
        )

        db.add_all([task1, task2, task3])
        await db.commit()
        await db.refresh(job)

        # Launch Celery conversion
        from app.workers.tasks import convert_audio_task
        celery_result = convert_audio_task.delay(job_id, str(input_path), output_format)

        return {
            "job_id": job_id,
            "input_file": file.filename,
            "output_file": f"{job_id}.{output_format}",
            "output_format": output_format,
            "status": "processing",
            "celery_task_id": celery_result.id,
        }


@router.get("/convert/{job_id}/download")
async def download_converted(
    job_id: str,
    request: Request,
    output_format: str = Query("mp3"),
    db: AsyncSession = Depends(get_async_session),
):
    """Download a converted audio file belonging to the current job."""
    from app.workers.tasks import is_safe_job_id, is_safe_output_format

    if not is_safe_job_id(job_id) or not is_safe_output_format(output_format):
        raise HTTPException(status_code=400, detail="Invalid job id or output format")

    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    current_user = getattr(request.state, "user", None)
    if current_user and job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    upload_dir = Path(settings.local_storage_path) / "audio_uploads"
    output_path = upload_dir / f"{job_id}.{output_format}"
    if not output_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        path=output_path,
        filename=f"converted.{output_format}",
        media_type=f"audio/{output_format}",
    )
