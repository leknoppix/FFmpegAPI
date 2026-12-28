"""v2 Jobs endpoints – CloudConvert-compatible."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.auth import get_current_user_dep as get_auth_dependency
from app.database.session import get_async_session
from app.models import Job, Task, User
from app.schemas.job import JobCreate, JobResponse, DataResponse

router = APIRouter(tags=["v2 Jobs"])


def _current_user(request: Request):
    return getattr(request.state, "user", None)


def _current_token(request: Request):
    return getattr(request.state, "api_token", None)


# Supported audio formats
SUPPORTED_OUTPUT = {"mp3", "wav", "ogg", "flac", "m4a", "aac", "opus"}


def _task_to_dict(task: Task, request: Request) -> Dict[str, Any]:
    """Convert a Task model to a CloudConvert v2 API response dict."""
    res = {
        "id": str(task.id),
        "name": task.name,
        "operation": task.operation,
        "status": task.status,
        "created_at": task.created_at.isoformat(),
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "ended_at": task.ended_at.isoformat() if task.ended_at else None,
        "message": task.message,
        "code": task.code,
    }

    if task.result:
        res["result"] = task.result

    # Add form for import/upload
    if task.operation == "import/upload" and task.status == "waiting":
        res["result"] = {
            "form": {
                "url": f"{settings.app_base_url}/v2/upload/{task.job_id}",
                "method": "POST",
                "parameters": {
                    "job_id": task.job_id,
                    "task_id": task.id
                }
            }
        }

    return res


def _job_to_dict(job: Job, request: Request, include_tasks: bool = True) -> Dict[str, Any]:
    """Convert a Job model to a CloudConvert v2 API response dict."""
    res = {
        "id": str(job.id),
        "tag": job.tag,
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "ended_at": job.ended_at.isoformat() if job.ended_at else None,
        "links": {
            "self": f"{settings.app_base_url}/v2/jobs/{job.id}"
        }
    }

    if include_tasks and job.tasks:
        res["tasks"] = [_task_to_dict(t, request) for t in job.tasks]

    return res


@router.post("/jobs", response_model=DataResponse, status_code=201)
async def create_job(
    request: Request,
    job_in: JobCreate,
    db: AsyncSession = Depends(get_async_session),
):
    """Create a new conversion job (CloudConvert v2 compatible)."""
    job_id = str(uuid.uuid4())
    current_user = _current_user(request)
    current_token = _current_token(request)

    # Create Job
    job = Job(
        id=job_id,
        tag=job_in.tag,
        webhook_url=job_in.webhook_url,
        status="processing",
        created_at=datetime.utcnow(),
        user_id=current_user.id if current_user else None,
        project_id=current_token.project_id if current_token else None,
    )
    db.add(job)

    # Create Tasks
    tasks_map = {}
    for name, task_in in job_in.tasks.items():
        task = Task(
            id=str(uuid.uuid4()),
            name=name,
            operation=task_in.operation,
            status="waiting",
            input_names=task_in.input if isinstance(task_in.input, list) else ([task_in.input] if task_in.input else []),
            input_format=task_in.input_format,
            output_format=task_in.output_format,
            options=task_in.model_dump(exclude={"operation", "input", "input_format", "output_format"}),
            job_id=job_id,
            created_at=datetime.utcnow()
        )
        # If it's an import/upload, it's ready for upload
        if task.operation == "import/upload":
            task.status = "waiting"

        db.add(task)
        tasks_map[name] = task

    await db.commit()

    # Reload job with tasks explicitly
    stmt = select(Job).where(Job.id == job_id).options(selectinload(Job.tasks))
    result = await db.execute(stmt)
    job = result.scalar_one()

    return {"data": _job_to_dict(job, request)}


@router.get("/jobs", response_model=Dict[str, Any])
async def list_jobs(
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    page: int = 1,
    per_page: int = 50,
    tag: Optional[str] = None,
    status: Optional[str] = None,
):
    """List jobs with optional filters."""
    current_user = _current_user(request)
    stmt = select(Job)
    if current_user:
        stmt = stmt.where(Job.user_id == current_user.id)

    if tag:
        stmt = stmt.where(Job.tag == tag)
    if status:
        stmt = stmt.where(Job.status == status)

    stmt = stmt.offset((page - 1) * per_page).limit(per_page).order_by(Job.created_at.desc())

    result = await db.execute(stmt)
    jobs = result.scalars().all()

    return {
        "data": [_job_to_dict(j, request, include_tasks=False) for j in jobs],
        "links": {
            "first": f"{settings.app_base_url}/v2/jobs?page=1",
            "next": f"{settings.app_base_url}/v2/jobs?page={page+1}" if len(jobs) == per_page else None,
        },
        "meta": {"page": page, "per_page": per_page}
    }


@router.get("/jobs/{job_id}", response_model=DataResponse)
async def get_job(
    job_id: str,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
):
    """Get a single job with its tasks."""
    current_user = _current_user(request)
    stmt = select(Job).where(Job.id == job_id).options(selectinload(Job.tasks))
    result = await db.execute(stmt)
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if current_user and job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    return {"data": _job_to_dict(job, request)}


@router.delete("/jobs/{job_id}", status_code=204)
async def delete_job(
    job_id: str,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
):
    """Delete a job."""
    current_user = _current_user(request)
    stmt = select(Job).where(Job.id == job_id).options(selectinload(Job.tasks))
    result = await db.execute(stmt)
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    if current_user and job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    await db.delete(job)
    await db.commit()
    return None
