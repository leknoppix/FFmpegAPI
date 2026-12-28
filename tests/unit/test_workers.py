"""Unit tests for FFmpeg task validation and execution."""

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.workers import tasks as worker_tasks


class FakeQuery:
    def __init__(self, job):
        self.job = job

    def get(self, job_id):
        return self.job if self.job.id == job_id else None


class FakeSyncSession:
    def __init__(self, job):
        self.job = job
        self.commits = 0
        self.closed = False

    def query(self, model):
        return FakeQuery(self.job)

    def commit(self):
        self.commits += 1

    def close(self):
        self.closed = True


def make_job(job_id="job-1"):
    return SimpleNamespace(
        id=job_id,
        status="waiting",
        ended_at=None,
        tasks=[],
    )


@pytest.mark.parametrize("job_id", ["../outside", "a/b", "", "job id"])
def test_convert_task_rejects_unsafe_job_ids(job_id):
    result = worker_tasks.convert_audio_task(job_id, "input.mp3", "mp3")

    assert result["status"] == "failed"
    assert result["error"] == "Invalid job id"


def test_convert_task_runs_ffmpeg_without_shell_and_stores_result(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "local_storage_path", str(tmp_path))
    job = make_job()
    session = FakeSyncSession(job)
    monkeypatch.setattr(worker_tasks, "get_sync_session", lambda: session)
    source = tmp_path / "source.mp3"
    source.write_bytes(b"source")
    commands = []

    def fake_run(command, capture_output, timeout):
        commands.append(command)
        Path(command[-1]).write_bytes(b"converted")
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(worker_tasks.subprocess, "run", fake_run)

    result = worker_tasks.convert_audio_task("job-1", str(source), "mp3")

    assert result["status"] == "completed"
    assert commands[0][:3] == ["ffmpeg", "-y", "-i"]
    assert isinstance(commands[0], list)
    assert (tmp_path / "audio_uploads" / "job-1.mp3").read_bytes() == b"converted"
    assert job.status == "finished"
    assert session.commits > 0
    assert session.closed is True


def test_convert_task_marks_job_as_failed_on_timeout(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "local_storage_path", str(tmp_path))
    job = make_job()
    session = FakeSyncSession(job)
    monkeypatch.setattr(worker_tasks, "get_sync_session", lambda: session)
    source = tmp_path / "source.mp3"
    source.write_bytes(b"source")

    def fake_run(command, capture_output, timeout):
        raise subprocess.TimeoutExpired(cmd=command, timeout=timeout)

    monkeypatch.setattr(worker_tasks.subprocess, "run", fake_run)

    result = worker_tasks.convert_audio_task("job-1", str(source), "mp3")

    assert result["status"] == "failed"
    assert result["error"] == "Conversion timed out"
    assert job.status == "error"
    assert session.closed is True
