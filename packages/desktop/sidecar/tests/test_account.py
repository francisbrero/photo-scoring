"""Desktop settings and cloud session boundaries with local fixtures."""

import os

import httpx
import pytest
from fastapi.testclient import TestClient

from handlers import auth, preferences
from server import app


@pytest.mark.parametrize("operation", ["login", "signup"])
def test_account_balance_logout_and_service_outage(operation, tmp_path, monkeypatch):
    file = tmp_path / "settings.json"
    monkeypatch.setattr(preferences, "SETTINGS_FILE", file)
    preferences.update_settings(openrouter_api_key="test-key")
    monkeypatch.setattr(auth, "CLOUD_API_URL", "https://local.invalid")
    status = 200

    def handle(request):
        if request.url.path == "/api/auth/" + operation:
            return httpx.Response(200, json={"access_token": "local-session"})
        assert request.headers["authorization"] == "Bearer local-session"
        if request.url.path == "/api/auth/logout":
            return httpx.Response(status)
        assert request.url.path == "/api/auth/me"
        return httpx.Response(
            status,
            json={"id": "user", "credit_balance": 7, "email": "demo@example.test"},
        )

    factory = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda: factory(transport=httpx.MockTransport(handle))
    )
    client = TestClient(app)
    result = client.post(
        "/api/auth/" + operation,
        json={"email": "demo@example.test", "password": "testing-only"},
    )
    assert result.status_code == 200 and result.json()["credits"] == 7
    assert client.get("/api/auth/status").json()["credits"] == 7
    status = 503
    assert client.get("/api/auth/status").json()["credits"] == 7
    assert auth.get_auth_token() == "local-session"
    assert "testing-only" not in file.read_text()
    if os.name == "posix":
        assert file.stat().st_mode & 0o077 == 0
    if operation == "login":
        assert client.post("/api/auth/logout").json()["status"] == "local"
    else:
        status = 401
        assert not client.get("/api/auth/status").json()["authenticated"]
    assert preferences.load_settings() == {"openrouter_api_key": "test-key"}


def test_signup_awaiting_confirmation(tmp_path, monkeypatch):
    file = tmp_path / "settings.json"
    monkeypatch.setattr(preferences, "SETTINGS_FILE", file)
    factory = httpx.AsyncClient
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json={"detail": "Please check your email"})
    )
    monkeypatch.setattr(httpx, "AsyncClient", lambda: factory(transport=transport))
    result = TestClient(app).post(
        "/api/auth/signup",
        json={"email": "new@example.test", "password": "testing-only"},
    )
    assert result.status_code == 200 and not result.json()["authenticated"]
    assert "confirm" in result.json()["message"]
    assert not file.exists()


def test_damaged_preferences_preserved(tmp_path, monkeypatch):
    file = tmp_path / "settings.json"
    monkeypatch.setattr(preferences, "SETTINGS_FILE", file)
    file.write_text("invalid json")
    with pytest.raises(ValueError):
        preferences.update_settings(sync_cursor_since="today")
    assert file.read_text() == "invalid json"
