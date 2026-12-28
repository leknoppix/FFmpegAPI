"""Regression tests for the public API routes and request authorization."""

from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.v2.audio import download_converted
from app.api.v2.jobs import delete_job, get_job, list_jobs
from app.api.v2.tasks import list_tasks
from app.api.v2.uploads import upload_file
from app.main import app


class FakeResult:
    def __init__(self, value=None):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalars(self):
        return self

    def all(self):
        if self.value is None:
            return []
        return self.value if isinstance(self.value, list) else [self.value]


class FakeAsyncSession:
    def __init__(self, value=None):
        self.value = value
        self.statements = []

    async def execute(self, statement):
        self.statements.append(statement)
        return FakeResult(self.value)

    async def commit(self):
        return None


def make_request(user_id=None, project_id=None):
    user = SimpleNamespace(id=user_id, is_active=True) if user_id is not None else None
    token = SimpleNamespace(project_id=project_id) if project_id is not None else None
    return SimpleNamespace(state=SimpleNamespace(user=user, api_token=token))


def make_job(user_id=1):
    return SimpleNamespace(
        id="job-1",
        user_id=user_id,
        project_id=None,
        tag=None,
        status="finished",
        webhook_url=None,
        created_at=datetime(2026, 1, 1),
        started_at=None,
        ended_at=None,
        tasks=[],
    )


def test_openapi_exposes_upload_route():
    paths = app.openapi()["paths"]
    assert "/v2/upload/{job_id}" in paths
    assert "post" in paths["/v2/upload/{job_id}"]


@pytest.mark.asyncio
async def test_list_jobs_uses_request_principal():
    db = FakeAsyncSession([])
    result = await list_jobs(request=make_request(user_id=7), db=db)

    assert result["data"] == []
    assert len(db.statements) == 1
    assert "jobs.user_id" in str(db.statements[0])


@pytest.mark.asyncio
async def test_list_tasks_uses_request_principal():
    db = FakeAsyncSession([])
    result = await list_tasks(request=make_request(user_id=7), db=db)

    assert result["data"] == []
    assert len(db.statements) == 1


@pytest.mark.asyncio
async def test_get_job_denies_another_users_job():
    db = FakeAsyncSession(make_job(user_id=2))

    with pytest.raises(HTTPException) as error:
        await get_job(job_id="job-1", request=make_request(user_id=1), db=db)

    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_delete_job_denies_another_users_job():
    db = FakeAsyncSession(make_job(user_id=2))

    with pytest.raises(HTTPException) as error:
        await delete_job(job_id="job-1", request=make_request(user_id=1), db=db)

    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_upload_denies_another_users_job():
    db = FakeAsyncSession(make_job(user_id=2))

    with pytest.raises(HTTPException) as error:
        await upload_file(
            job_id="job-1",
            request=make_request(user_id=1),
            file=None,
            db=db,
        )

    assert error.value.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "job_id,output_format",
    [("../outside", "mp3"), ("job-1", "../../etc/passwd")],
)
async def test_download_rejects_unsafe_paths(job_id, output_format):
    with pytest.raises(HTTPException) as error:
        await download_converted(
            job_id=job_id,
            request=make_request(user_id=1),
            output_format=output_format,
            db=FakeAsyncSession(),
        )

    assert error.value.status_code == 400


def test_security_headers_are_applied_to_public_routes():
    from fastapi.testclient import TestClient

    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "content-security-policy" in response.headers
