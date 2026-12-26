"""Security tests for the audio converter."""
import pytest
import hmac
import hashlib
from unittest.mock import MagicMock
import os
import sys

# Add the app directory to the path for imports
sys.path.insert(0, os.getcwd())

from app.web.routes import sign_cookie, verify_cookie


# ============================================================
# 1. Cookie signature tests
# ============================================================
def test_sign_and_verify_cookie():
    """Cookie signing/verification roundtrip works."""
    original = "user@example.com"
    signed = sign_cookie(original)
    assert verify_cookie(signed) == original

def test_verify_cookie_tampered():
    """Tampered cookie should fail verification."""
    original = "user@example.com"
    signed = sign_cookie(original)
    parts = signed.rsplit(".", 1)
    tampered = f"{parts[0]}.deadbeef"  # wrong signature
    assert verify_cookie(tampered) is None

def test_verify_cookie_missing():
    """Missing cookie should return None."""
    assert verify_cookie(None) is None
    assert verify_cookie("") is None
    assert verify_cookie("nonsense") is None

def test_verify_cookie_unsigned():
    """Unsigned cookie (no dot) should return None."""
    assert verify_cookie("justvalue") is None


# ============================================================
# 2. Output format allowlist tests
# ============================================================
from app.workers.tasks import is_safe_output_format


@pytest.mark.parametrize("fmt,expected", [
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
])
def test_is_safe_output_format(fmt, expected):
    assert is_safe_output_format(fmt) == expected


# ============================================================
# 3. Webhook URL validation tests
# ============================================================
from app.workers.tasks import is_valid_webhook_url


@pytest.mark.parametrize("url,expected", [
    ("https://example.com/webhook", True),
    ("http://example.com/hook", True),
    ("https://user:pass@example.com", False),  # credentials
    ("file:///etc/passwd", False),
    ("ftp://example.com", False),
    ("javascript:alert(1)", False),
    ("https://127.0.0.1/hook", False),
    ("https://localhost/hook", False),
    ("https://10.0.0.1/hook", False),
    ("https://192.168.1.1/hook", False),
    ("https://192.168.0.1/hook", False),
    ("https://172.16.0.1/hook", False),
])
def test_is_valid_webhook_url(url, expected):
    assert is_valid_webhook_url(url) == expected


# ============================================================
# 4. CORS origins test
# ============================================================
from app.main import app
from starlette.middleware.cors import CORSMiddleware


def test_cors_origins_not_wildcard():
    """CORS should not allow all origins."""
    cors_middleware = None
    for m in app.user_middleware:
        if m.cls.__name__ == "CORSMiddleware":
            cors_middleware = m
            break

    if cors_middleware:
        # Extract the kwargs
        kwargs = cors_middleware.kwargs
        assert "*" not in kwargs.get("allow_origins", [])


# ============================================================
# 5. XSS escape test
# ============================================================
def test_html_escape_used():
    """render_page should use html.escape."""
    import inspect
    import app.web.routes as routes_module
    source = inspect.getsource(routes_module.render_page)
    assert "html.escape" in source


if __name__ == "__main__":
    print("Security tests ready. Run with pytest.")
