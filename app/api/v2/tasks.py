"""v2 Tasks endpoints – CloudConvert-compatible."""

from typing import Any, Dict, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.auth import get_current_user_dep as get_auth_dependency
from app.database.session import get_async_session
from app.models import Task, Job, User
from app.schemas.job import DataResponse

router = APIRouter(tags=["v2 Tasks"])


def _current_user(request: Request):
    return getattr(request.state, "user", None)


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


@router.get("/tasks", response_model=Dict[str, Any])
async def list_tasks(
    request: Request,
    db: AsyncSession = Depends(get_async_session),
    page: int = 1,
    per_page: int = 50,
):
    """List tasks."""
    current_user = _current_user(request)
    stmt = select(Task).join(Job)
    if current_user:
        stmt = stmt.where(Job.user_id == current_user.id)

    stmt = stmt.offset((page - 1) * per_page).limit(per_page).order_by(Task.created_at.desc())

    result = await db.execute(stmt)
    tasks = result.scalars().all()

    return {
        "data": [_task_to_dict(t, request) for t in tasks],
        "links": {
            "first": f"{settings.app_base_url}/v2/tasks?page=1",
            "next": f"{settings.app_base_url}/v2/tasks?page={page+1}" if len(tasks) == per_page else None,
        },
        "meta": {"page": page, "per_page": per_page}
    }


@router.get("/tasks/{task_id}", response_model=DataResponse)
async def get_task(
    task_id: str,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
):
    """Get a single task."""
    current_user = _current_user(request)
    stmt = select(Task).where(Task.id == task_id).options(selectinload(Task.job))
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if current_user and task.job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    return {"data": _task_to_dict(task, request)}


@router.post("/tasks/{task_id}/cancel", response_model=DataResponse)
async def cancel_task(
    task_id: str,
    request: Request,
    db: AsyncSession = Depends(get_async_session),
):
    """Cancel a task (idempotent)."""
    current_user = _current_user(request)
    stmt = select(Task).where(Task.id == task_id).options(selectinload(Task.job))
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if current_user and task.job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    if task.status not in ["finished", "error"]:
        task.status = "error"
        task.message = "Cancelled by user"
        task.ended_at = datetime.utcnow()
        await db.commit()

    return {"data": _task_to_dict(task, request)}
