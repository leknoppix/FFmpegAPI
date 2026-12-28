"""v2 Uploads endpoint."""

import os
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_async_session
from app.core.config import settings
from app.models import Job, Task
from app.workers.tasks import convert_audio_task

router = APIRouter(tags=["v2 Uploads"])


@router.post("/upload/{job_id}", status_code=200)
async def upload_file(
    job_id: str,
    request: Request,
    file: UploadFile = File(...),
    task_id: str = Form(None),
    db: AsyncSession = Depends(get_async_session),
):
    """Upload a file for a job task (CloudConvert import/upload target)."""
    # Fetch job
    stmt = select(Job).where(Job.id == job_id).options(selectinload(Job.tasks))
    result = await db.execute(stmt)
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    current_user = getattr(request.state, "user", None)
    if current_user and job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Find import/upload task
    import_task = None
    for t in job.tasks:
        if t.operation == "import/upload" and (task_id is None or t.id == task_id):
            import_task = t
            break

    if not import_task:
        raise HTTPException(status_code=400, detail="No pending import/upload task found for this job")

    # Save file
    input_ext = Path(file.filename or "").suffix.lower()
    supported_input = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus"}
    if input_ext not in supported_input:
        raise HTTPException(status_code=400, detail="Unsupported input format")

    upload_dir = Path(settings.local_storage_path) / "audio_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    input_path = upload_dir / f"{job_id}.input{input_ext}"

    with open(input_path, "wb") as f:
        content = await file.read()
        f.write(content)

    # Update import task
    import_task.status = "finished"
    import_task.ended_at = datetime.utcnow()
    import_task.result = {
        "files": [{
            "filename": file.filename,
            "size": input_path.stat().st_size
        }]
    }

    # Trigger one worker for all convert tasks declared by the job. The worker
    # produces each requested output and fills the corresponding export result.
    convert_tasks = [t for t in job.tasks if t.operation == "convert"]
    if convert_tasks:
        for convert_task in convert_tasks:
            convert_task.status = "processing"
            convert_task.started_at = datetime.utcnow()
        output_format = convert_tasks[0].output_format or "mp3"
        celery_result = convert_audio_task.delay(job_id, str(input_path), output_format)

    await db.commit()

    return {
        "status": "success",
        "job_id": job_id,
        "task_id": import_task.id,
        "message": "File uploaded successfully, processing started"
    }
