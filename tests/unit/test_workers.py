"""Unit tests for FFmpeg task validation and execution."""

import os
import subprocess
import time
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


def make_job(job_id="job-1", tasks=None):
    return SimpleNamespace(
        id=job_id,
        status="waiting",
        ended_at=None,
        tasks=[] if tasks is None else tasks,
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
    assert commands[0][-4:-1] == ["-map", "0:a:0", "-vn"]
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


def test_convert_task_exports_each_requested_format(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "local_storage_path", str(tmp_path))

    def make_task(operation, name, output_format=None, input_names=None):
        return SimpleNamespace(
            operation=operation,
            name=name,
            output_format=output_format,
            input_names=input_names or [],
            status="waiting",
            started_at=None,
            ended_at=None,
            result=None,
            message=None,
        )

    job = make_job(tasks=[
        make_task("convert", "convert-mp3", "mp3", ["upload-source"]),
        make_task("convert", "convert-aac", "m4a", ["upload-source"]),
        make_task("convert", "convert-ogg", "ogg", ["upload-source"]),
        make_task("export/url", "export-mp3", input_names=["convert-mp3"]),
        make_task("export/url", "export-aac", input_names=["convert-aac"]),
        make_task("export/url", "export-ogg", input_names=["convert-ogg"]),
    ])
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
    assert len(result["files"]) == 3
    assert len(commands) == 3
    assert job.status == "finished"
    assert job.tasks[3].result["files"][0]["url"].endswith("output_format=mp3")
    assert job.tasks[4].result["files"][0]["url"].endswith("output_format=m4a")
    assert job.tasks[5].result["files"][0]["url"].endswith("output_format=ogg")
    assert (tmp_path / "audio_uploads" / "job-1.mp3").exists()
    assert (tmp_path / "audio_uploads" / "job-1.m4a").exists()
    assert (tmp_path / "audio_uploads" / "job-1.ogg").exists()


def test_cleanup_expired_files_uses_temporary_and_default_retention(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "local_storage_path", str(tmp_path))
    monkeypatch.setattr(settings, "default_file_retention_hours", 12)
    monkeypatch.setattr(settings, "temp_file_retention_hours", 1)
    monkeypatch.setattr(settings, "failed_file_retention_hours", 2)

    upload_dir = tmp_path / "audio_uploads"
    upload_dir.mkdir()
    temporary = upload_dir / "job-1.input.mp3"
    converted = upload_dir / "job-1.m4a"
    temporary.write_bytes(b"source")
    converted.write_bytes(b"converted")
    old = time.time() - 2 * 3600
    os.utime(temporary, (old, old))
    os.utime(converted, (old, old))

    job = make_job()
    job.status = "finished"
    session = FakeSyncSession(job)
    monkeypatch.setattr(worker_tasks, "get_sync_session", lambda: session)

    result = worker_tasks.cleanup_expired_files()

    assert result["deleted"] == 1
    assert not temporary.exists()
    assert converted.exists()


def test_cleanup_expired_files_uses_failed_retention(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "local_storage_path", str(tmp_path))
    monkeypatch.setattr(settings, "default_file_retention_hours", 12)
    monkeypatch.setattr(settings, "temp_file_retention_hours", 12)
    monkeypatch.setattr(settings, "failed_file_retention_hours", 2)

    upload_dir = tmp_path / "audio_uploads"
    upload_dir.mkdir()
    failed_output = upload_dir / "job-1.m4a"
    failed_output.write_bytes(b"")
    old = time.time() - 3 * 3600
    os.utime(failed_output, (old, old))

    job = make_job()
    job.status = "error"
    session = FakeSyncSession(job)
    monkeypatch.setattr(worker_tasks, "get_sync_session", lambda: session)

    result = worker_tasks.cleanup_expired_files()

    assert result["deleted"] == 1
    assert not failed_output.exists()
