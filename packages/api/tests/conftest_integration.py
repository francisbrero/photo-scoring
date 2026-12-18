"""Integration test fixtures using local Supabase.

These tests require local Supabase to be running:
    supabase start

Run integration tests with:
    pytest tests/ -m integration
"""

import os
import uuid
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from PIL import Image
from supabase import Client, create_client

# Local Supabase credentials (from `supabase status`)
LOCAL_SUPABASE_PORT = int(os.getenv("PHOTO_SCORE_TEST_SUPABASE_PORT", "54321"))
LOCAL_SUPABASE_URL = f"http://127.0.0.1:{LOCAL_SUPABASE_PORT}"
LOCAL_SUPABASE_SERVICE_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImV4cCI6MTk4MzgxMjk5Nn0."
    "EGIM96RAZx35lJzdJsyH-qQwv8Hdp7fsn3W0YpN81IU"
)
LOCAL_SUPABASE_ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9."
    "CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0"
)
LOCAL_JWT_SECRET = "super-secret-jwt-token-with-at-least-32-characters-long"


INTERNAL_HEADERS = {"X-Internal-Key": "local-test-worker"}


def is_supabase_running() -> bool:
    """Check if local Supabase is running."""
    import httpx

    try:
        response = httpx.get(f"{LOCAL_SUPABASE_URL}/rest/v1/", timeout=2)
        return response.status_code in (200, 401)  # 401 means it's running but needs auth
    except Exception:
        return False


# Skip integration tests if Supabase is not running
requires_supabase = pytest.mark.skipif(
    not is_supabase_running(), reason="Local Supabase not running. Start with: supabase start"
)


@pytest.fixture
def supabase_admin() -> Client:
    """Create Supabase admin client with service role key."""
    if not is_supabase_running():
        pytest.skip("Local Supabase not running")
    return create_client(LOCAL_SUPABASE_URL, LOCAL_SUPABASE_SERVICE_KEY)


@pytest.fixture
def integration_client(monkeypatch):
    """Create test client connected to local Supabase."""
    from api.config import get_settings

    get_settings.cache_clear()

    monkeypatch.setenv("SUPABASE_URL", LOCAL_SUPABASE_URL)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", LOCAL_SUPABASE_SERVICE_KEY)
    monkeypatch.setenv("SUPABASE_JWT_SECRET", LOCAL_JWT_SECRET)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("INTERNAL_API_KEY", INTERNAL_HEADERS["X-Internal-Key"])
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_fake")

    from api.main import create_app

    app = create_app()
    return TestClient(app)


@pytest.fixture
def test_user(supabase_admin) -> dict:
    """Create a test user in local Supabase and return user info."""
    email = f"test_{uuid.uuid4().hex[:8]}@example.com"
    password = "testpassword123"

    # Create user via admin API
    response = supabase_admin.auth.admin.create_user(
        {
            "email": email,
            "password": password,
            "email_confirm": True,  # Auto-confirm email
        }
    )

    user = response.user
    yield {
        "id": user.id,
        "email": email,
        "password": password,
    }

    # Cleanup: delete user after test
    try:
        supabase_admin.auth.admin.delete_user(user.id)
    except Exception:
        pass


@pytest.fixture
def test_user_token(test_user) -> str:
    """Create a valid JWT token for the test user."""
    payload = {
        "sub": test_user["id"],
        "email": test_user["email"],
        "role": "authenticated",
        "aud": "authenticated",
        "iat": 1704067200,
        "exp": 1988150400,  # Far future
    }
    return jwt.encode(payload, LOCAL_JWT_SECRET, algorithm="HS256")


@pytest.fixture
def auth_headers(test_user_token) -> dict:
    """Return authorization headers for test user."""
    return {"Authorization": f"Bearer {test_user_token}"}


@pytest.fixture
def sample_jpeg_bytes() -> bytes:
    """Generate an actual JPEG without reading a personal collection."""
    data = BytesIO()
    Image.new("RGB", (96, 72), "coral").save(data, format="JPEG")
    return data.getvalue()


@pytest.fixture
def cleanup_storage(supabase_admin, test_user):
    """Clean up storage after tests."""
    yield
    # Delete all files for test user
    try:
        files = supabase_admin.storage.from_("photos").list(test_user["id"])
        if files:
            paths = [f"{test_user['id']}/{f['name']}" for f in files]
            supabase_admin.storage.from_("photos").remove(paths)
    except Exception:
        pass


@pytest.fixture
def mock_openrouter(monkeypatch):
    """Exercise production formatting and caching, substituting only the provider."""
    from unittest.mock import Mock

    from api.services.openrouter import OpenRouterService, Review

    review = Review.model_validate(
        {
            "attributes": {
                "composition": 0.7,
                "subject_strength": 0.8,
                "visual_appeal": 0.75,
                "sharpness": 0.9,
                "exposure_balance": 0.85,
                "noise_level": 0.1,
            },
            "metadata": {
                "description": "A test photograph showing a landscape scene.",
                "location_name": "Test Location",
                "location_country": "Test Country",
            },
            "features": {
                "scene_type": "landscape",
                "main_subject": "mountain range with dramatic sky",
                "subject_position": "center",
                "background": "clean",
                "lighting": "golden_hour",
                "color_palette": "warm",
                "depth_of_field": "deep",
                "motion": "static",
                "human_presence": "none",
                "text_or_signs": False,
                "weather_visible": "clear",
                "time_of_day": "golden_hour",
                "technical_issues": [],
                "notable_elements": ["dramatic clouds", "mountain peaks", "warm light"],
                "estimated_location_type": "mountain",
            },
            "critique": {
                "summary": "Warm light separates the mountain ridges from the sky.",
                "working_well": ["Side light reveals texture on the peaks."],
                "could_improve": ["The empty foreground distracts from the distant ridge."],
                "key_recommendation": "Try cropping the lower edge just above the rocks.",
            },
        }
    )
    provider = Mock(return_value=review)
    monkeypatch.setattr(OpenRouterService, "_call_api", provider)
    return provider
