"""Local admin session cookie (R25) tests."""

from __future__ import annotations

from pathlib import Path

from app import db
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient

HEADERS = {"X-Session-ID": "admin-session-workspace"}


def _client(tmp_path: Path, token: str = "admin-secret-42"):
    settings = Settings(
        host="127.0.0.1",
        data_dir=tmp_path / "admin_session",
        database_url=f"sqlite:///{tmp_path / 'admin_session' / 'hydro.db'}",
        local_admin_token=token,
    )
    app = create_app(settings)
    return settings, TestClient(app)


def test_admin_session_cookie_roundtrip_and_logout(tmp_path: Path):
    _, client = _client(tmp_path)
    try:
        with client as tc:
            denied = tc.get("/api/system/db-stats", headers=HEADERS)
            assert denied.status_code == 403
            assert denied.json()["code"] == "admin_token_required"

            wrong = tc.post(
                "/api/system/admin/session",
                json={"token": "wrong-token"},
                headers=HEADERS,
            )
            assert wrong.status_code == 403

            issued = tc.post(
                "/api/system/admin/session",
                json={"token": "admin-secret-42"},
                headers=HEADERS,
            )
            assert issued.status_code == 200, issued.text
            assert issued.json() == {"authenticated": True, "expires_in_s": 1800}
            cookie = issued.headers.get("set-cookie", "").lower()
            assert "hydro_admin_session=" in cookie
            assert "httponly" in cookie
            assert "samesite=strict" in cookie
            assert "admin-secret-42" not in issued.text

            status = tc.get("/api/system/admin/session", headers=HEADERS).json()
            assert status["required"] is True
            assert status["authenticated"] is True

            ok = tc.get("/api/system/db-stats", headers=HEADERS)
            assert ok.status_code == 200, ok.text

            logout = tc.delete("/api/system/admin/session", headers=HEADERS)
            assert logout.status_code == 204
            assert (
                tc.get("/api/system/admin/session", headers=HEADERS).json()["authenticated"]
                is False
            )
            assert tc.get("/api/system/db-stats", headers=HEADERS).status_code == 403
    finally:
        db.dispose_database()


def test_admin_session_endpoint_requires_configured_token(tmp_path: Path):
    _, client = _client(tmp_path, token="")
    try:
        with client as tc:
            res = tc.post(
                "/api/system/admin/session",
                json={"token": "anything"},
                headers=HEADERS,
            )
            assert res.status_code == 400
            assert res.json()["code"] == "admin_token_not_configured"
            status = tc.get("/api/system/admin/session", headers=HEADERS).json()
            assert status["required"] is False
            assert status["authenticated"] is False
    finally:
        db.dispose_database()


def test_admin_session_cookie_is_invalid_for_other_token(tmp_path: Path):
    cookie_value = ""
    _, client = _client(tmp_path, token="first-token")
    try:
        with client as tc:
            issued = tc.post(
                "/api/system/admin/session",
                json={"token": "first-token"},
                headers=HEADERS,
            )
            assert issued.status_code == 200
            cookie_value = tc.cookies.get("hydro_admin_session") or ""
            assert cookie_value
            assert tc.get("/api/system/db-stats", headers=HEADERS).status_code == 200
    finally:
        db.dispose_database()

    # A new process with a rotated token must reject the previously issued cookie.
    _, client2 = _client(tmp_path, token="second-token")
    try:
        with client2 as tc:
            replay = tc.get(
                "/api/system/db-stats",
                headers={**HEADERS, "Cookie": f"hydro_admin_session={cookie_value}"},
            )
            assert replay.status_code == 403
    finally:
        db.dispose_database()
