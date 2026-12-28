"""Behavioral security tests for the audio converter."""

import pytest
from fastapi.testclient import TestClient
from starlette.middleware.cors import CORSMiddleware

from app.main import app
from app.web.routes import render_page, sign_cookie, verify_cookie
from app.workers.tasks import is_safe_output_format, is_safe_job_id, is_valid_webhook_url


def test_sign_and_verify_cookie():
    original = "user@example.com"
    assert verify_cookie(sign_cookie(original)) == original


@pytest.mark.parametrize("cookie", [None, "", "nonsense", "justvalue"])
def test_verify_cookie_rejects_missing_or_unsigned_values(cookie):
    assert verify_cookie(cookie) is None


def test_verify_cookie_rejects_tampering():
    signed = sign_cookie("user@example.com")
    value, _ = signed.rsplit(".", 1)
    assert verify_cookie(f"{value}.deadbeef") is None


@pytest.mark.parametrize(
    "fmt,expected",
    [
        ("mp3", True),
        ("wav", True),
        ("ogg", True),
        ("flac", True),
        ("m4a", True),
        ("aac", True),
        ("opus", True),
        ("exe", False),
        ("bat", False),
        ("py", False),
        ("sh", False),
        ("../etc/passwd", False),
        ("../../etc/passwd", False),
        ("..\\..\\windows\\system32", False),
        ("", False),
    ],
)
def test_is_safe_output_format(fmt, expected):
    assert is_safe_output_format(fmt) is expected


@pytest.mark.parametrize("job_id", ["job-1", "job_123", "abc"])
def test_is_safe_job_id_accepts_stable_identifiers(job_id):
    assert is_safe_job_id(job_id) is True


@pytest.mark.parametrize("job_id", ["../outside", "a/b", "", "job id"])
def test_is_safe_job_id_rejects_path_like_identifiers(job_id):
    assert is_safe_job_id(job_id) is False


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://example.com/webhook", True),
        ("http://example.com/hook", True),
        ("https://user:pass@example.com", False),
        ("file:///etc/passwd", False),
        ("ftp://example.com", False),
        ("javascript:alert(1)", False),
        ("https://127.0.0.1/hook", False),
        ("https://localhost/hook", False),
        ("https://10.0.0.1/hook", False),
        ("https://192.168.1.1/hook", False),
        ("https://192.168.0.1/hook", False),
        ("https://172.16.0.1/hook", False),
    ],
)
def test_is_valid_webhook_url(url, expected):
    assert is_valid_webhook_url(url) is expected


def test_cors_origins_are_explicit_and_not_wildcard():
    cors_middleware = next(
        (middleware for middleware in app.user_middleware if middleware.cls is CORSMiddleware),
        None,
    )

    assert cors_middleware is not None
    assert "*" not in cors_middleware.kwargs.get("allow_origins", [])


def test_render_page_escapes_title():
    page = render_page("<p>Contenu</p>", title="<script>alert(1)</script>")

    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_security_headers_are_applied():
    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "content-security-policy" in response.headers
