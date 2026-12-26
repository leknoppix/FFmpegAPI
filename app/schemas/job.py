"""Job schemas."""

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel


class TaskCreate(BaseModel):
    operation: str
    input: Optional[str | list[str]] = None
    input_format: Optional[str] = None
    output_format: Optional[str] = None
    # generic options
    audio_codec: Optional[str] = None
    audio_bitrate: Optional[str] = None
    sample_rate: Optional[int] = None
    channels: Optional[int] = None
    audio_quality: Optional[Any] = None
    volume: Optional[float] = None
    normalize: Optional[bool] = None
    metadata: Optional[dict] = None


class JobCreate(BaseModel):
    tasks: dict[str, TaskCreate]
    tag: Optional[str] = None
    webhook_url: Optional[str] = None


class TaskResponse(BaseModel):
    id: str
    name: str
    operation: str
    status: str
    created_at: datetime
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    result: Optional[dict] = None
    message: Optional[str] = None
    code: Optional[str] = None

    class Config:
        from_attributes = True


class JobResponse(BaseModel):
    id: str
    tag: Optional[str] = None
    status: str
    created_at: datetime
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    tasks: Optional[list[TaskResponse]] = None
    links: Optional[dict] = None

    class Config:
        from_attributes = True


class DataResponse(BaseModel):
    data: Any
