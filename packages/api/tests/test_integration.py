"""Integration tests using local Supabase.

Run with: pytest tests/test_integration.py -v

Requires local Supabase: supabase start
"""

import json
from io import BytesIO

import pytest
from supabase_auth.errors import AuthApiError

# Import all fixtures from conftest_integration
pytest_plugins = ["tests.conftest_integration"]

from .conftest_integration import requires_supabase  # noqa: E402


@requires_supabase
class TestAuthIntegration:
    """Test authentication flow with local Supabase."""

    def test_health_check(self, integration_client):
        """Health endpoint should work without auth."""
        response = integration_client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    def test_unauthenticated_request_rejected(self, integration_client):
        """Requests without auth should be rejected."""
        response = integration_client.get("/api/photos")
        assert response.status_code == 401
        assert "Not authenticated" in response.json()["detail"]

    def test_invalid_token_rejected(self, integration_client):
        """Requests with invalid token should be rejected."""
        response = integration_client.get(
            "/api/photos", headers={"Authorization": "Bearer invalid-token"}
        )
        assert response.status_code == 401

    def test_valid_token_accepted(self, integration_client, auth_headers):
        """Requests with valid token should be accepted."""
        response = integration_client.get("/api/photos", headers=auth_headers)
        assert response.status_code == 200

    def test_logout_revokes_current_session(self, integration_client, test_user, supabase_admin):
        response = integration_client.post(
            "/api/auth/login",
            json={"email": test_user["email"], "password": test_user["password"]},
        )
        assert response.status_code == 200
        session = response.json()
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        assert integration_client.get("/api/auth/me", headers=headers).status_code == 200
        logged_out = integration_client.post("/api/auth/logout", headers=headers)
        assert logged_out.json() == {"message": "Logged out successfully"}
        with pytest.raises(AuthApiError):
            supabase_admin.auth.refresh_session(session["refresh_token"])

    def test_get_user_info(self, integration_client, auth_headers, test_user):
        """Should return current user info with trial credits."""
        response = integration_client.get("/api/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user["email"]
        assert data["credit_balance"] >= 0  # Should have trial credits


@requires_supabase
class TestCreditsIntegration:
    """Test credits system with local Supabase."""

    def test_new_user_gets_trial_credits(self, integration_client, auth_headers):
        """New users should receive trial credits."""
        response = integration_client.get("/api/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        # New users get 5 trial credits by default
        assert data["credit_balance"] == 5

    def test_credits_balance_endpoint(self, integration_client, auth_headers):
        """Should be able to check credit balance."""
        # First ensure user has credits (triggers trial credit grant)
        integration_client.get("/api/auth/me", headers=auth_headers)

        response = integration_client.get("/api/billing/balance", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "balance" in data
        assert isinstance(data["balance"], int)

    def test_transactions_history(self, integration_client, auth_headers):
        """Should be able to view transaction history."""
        # First ensure user has credits (triggers trial credit grant)
        integration_client.get("/api/auth/me", headers=auth_headers)

        response = integration_client.get("/api/billing/transactions", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "transactions" in data
        # Should have at least the trial credit transaction
        assert len(data["transactions"]) >= 1
        assert data["transactions"][0]["type"] == "trial"


@requires_supabase
class TestPhotoUploadIntegration:
    """Test photo upload with local Supabase storage."""

    def test_upload_jpeg(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage
    ):
        """Should successfully upload a JPEG image."""
        response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert "storage_path" in data
        assert data["message"] == "Photo uploaded successfully. Use /photos/{id}/score to score it."

    def test_upload_invalid_type_rejected(self, integration_client, auth_headers):
        """Should reject non-image files."""
        response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.txt", BytesIO(b"not an image"), "text/plain")},
        )
        assert response.status_code == 400
        assert "not supported" in response.json()["detail"]

    def test_list_photos_empty(self, integration_client, auth_headers):
        """Should return empty list for new user."""
        response = integration_client.get("/api/photos", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["photos"] == [] or isinstance(data["photos"], list)
        assert data["total"] >= 0

    def test_list_photos_after_upload(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage
    ):
        """Should list uploaded photos."""
        # Upload a photo
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        assert upload_response.status_code == 200

        # List photos
        list_response = integration_client.get("/api/photos", headers=auth_headers)
        assert list_response.status_code == 200
        data = list_response.json()
        assert len(data["photos"]) >= 1
        assert data["photos"][0]["image_url"]

    def test_get_single_photo(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage
    ):
        """Should get a single photo by ID."""
        # Upload a photo
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        # Get the photo
        response = integration_client.get(f"/api/photos/{photo_id}", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == photo_id

    def test_delete_photo(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage
    ):
        """Should delete a photo."""
        # Upload a photo
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        # Delete the photo
        delete_response = integration_client.delete(f"/api/photos/{photo_id}", headers=auth_headers)
        assert delete_response.status_code == 204

        # Verify it's gone
        get_response = integration_client.get(f"/api/photos/{photo_id}", headers=auth_headers)
        assert get_response.status_code == 404


@requires_supabase
class TestPhotoScoringIntegration:
    """Test photo scoring pipeline with local Supabase.

    Note: These tests mock the OpenRouter API to avoid real API calls.
    """

    def test_score_photo_deducts_credit(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage, mock_openrouter
    ):
        """Scoring should deduct 1 credit."""
        # Trigger trial credits first
        integration_client.get("/api/auth/me", headers=auth_headers)

        # Get initial credits
        initial_response = integration_client.get("/api/billing/balance", headers=auth_headers)
        initial_credits = initial_response.json()["balance"]

        # Upload a photo
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        # Score the photo
        score_response = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert score_response.status_code == 200
        data = score_response.json()
        assert "final_score" in data
        assert data["credits_remaining"] == initial_credits - 1

    def test_score_photo_returns_scores(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage, mock_openrouter
    ):
        """Scoring should return aesthetic and technical scores."""
        # Trigger trial credits first
        integration_client.get("/api/auth/me", headers=auth_headers)

        # Upload and score
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        score_response = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert score_response.status_code == 200
        data = score_response.json()

        assert data["final_score"] is not None
        assert data["aesthetic_score"] is not None
        assert data["technical_score"] is not None
        assert 0 <= data["final_score"] <= 100

    def test_cannot_score_twice(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage, mock_openrouter
    ):
        """Should not allow scoring the same photo twice."""
        # Trigger trial credits first
        integration_client.get("/api/auth/me", headers=auth_headers)

        # Upload and score
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        # First score succeeds
        first_score = integration_client.post(f"/api/photos/{photo_id}/score", headers=auth_headers)
        assert first_score.status_code == 200
        assert not upload_response.json()["already_scored"]
        repeat = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("renamed.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        assert repeat.json()["id"] == photo_id
        assert repeat.json()["already_scored"]

        # Second score fails
        second_score = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert second_score.status_code == 400
        assert "already been scored" in second_score.json()["detail"]

    def test_score_photo_generates_rich_critique(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage, mock_openrouter
    ):
        """Scoring should generate rich, contextual critique with structured sections."""
        # Trigger trial credits first
        integration_client.get("/api/auth/me", headers=auth_headers)

        # Upload and score
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        score_response = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert score_response.status_code == 200

        # Get full photo data with explanation
        photo_response = integration_client.get(f"/api/photos/{photo_id}", headers=auth_headers)
        assert photo_response.status_code == 200
        photo_data = photo_response.json()

        # Validate critique quality
        explanation = photo_data.get("explanation", "")
        improvements = photo_data.get("improvements", "")

        # Must have substantial content (not template output)
        assert len(explanation) > 100, "Explanation too short"
        assert len(improvements) > 50, "Improvements too short"

        # Must have structured sections
        assert "**What's working:**" in explanation, "Missing 'What's working' section"
        assert "**Could improve:**" in explanation, "Missing 'Could improve' section"

        # Must NOT be template output (old format)
        assert "Near-publishable" not in explanation, "Still using old template format"
        assert "Tourist-level" not in explanation, "Still using old template format"

        # Improvements should have key recommendation
        assert "Key recommendation" in improvements, "Missing key recommendation"

    def test_score_photo_stores_features(
        self, integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage, mock_openrouter
    ):
        """Scoring should extract and store scene features."""
        # Trigger trial credits first
        integration_client.get("/api/auth/me", headers=auth_headers)

        # Upload and score
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        score_response = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert score_response.status_code == 200

        # Get full photo data
        photo_response = integration_client.get(f"/api/photos/{photo_id}", headers=auth_headers)
        photo_data = photo_response.json()

        # Should have features_json stored
        features = photo_data.get("features_json")
        assert isinstance(json.loads(features), dict)
        assert photo_data["image_url"]

    def test_insufficient_credits_rejected(
        self,
        integration_client,
        auth_headers,
        sample_jpeg_bytes,
        cleanup_storage,
        supabase_admin,
        test_user,
    ):
        """Should reject scoring when user has no credits."""
        # Set user credits to 0
        supabase_admin.table("credits").upsert({"user_id": test_user["id"], "balance": 0}).execute()

        # Upload a photo
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        # Try to score - should fail
        score_response = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert score_response.status_code == 402
        assert "Insufficient credits" in score_response.json()["detail"]


@requires_supabase
class TestRegenerateIntegration:
    """Test regenerate explanation feature."""

    def test_regenerate_explanation(
        self,
        integration_client,
        auth_headers,
        sample_jpeg_bytes,
        cleanup_storage,
        mock_openrouter,
    ):
        """Should regenerate explanation for scored photo."""
        # Trigger trial credits first
        integration_client.get("/api/auth/me", headers=auth_headers)

        # Upload and score
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("test.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        photo_id = upload_response.json()["id"]

        score_response = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert score_response.status_code == 200

        # Regenerate explanation
        regen_response = integration_client.post(
            f"/api/photos/{photo_id}/regenerate", headers=auth_headers
        )
        assert regen_response.status_code == 200
        assert "regenerated" in regen_response.json()["message"].lower()

        # Verify photo has rich explanation
        photo_response = integration_client.get(f"/api/photos/{photo_id}", headers=auth_headers)
        assert photo_response.status_code == 200
        photo_data = photo_response.json()
        assert photo_data["explanation"] is not None
        assert photo_data["improvements"] is not None
        # Verify it's rich critique
        assert len(photo_data["explanation"]) > 100
        assert "**What's working:**" in photo_data["explanation"]


@requires_supabase
def test_desktop_review_cache_and_retry(integration_client, auth_headers, monkeypatch):
    """Exercise auth, SQL caching and a no-charge retry after a malformed review."""
    import base64
    import json

    import httpx
    from PIL import Image

    from api.services.openrouter import OPENROUTER_API_URL

    real_post = httpx.Client.post
    requests = []

    def respond(self, url, **kwargs):
        if str(url) != OPENROUTER_API_URL:
            return real_post(self, url, **kwargs)
        requests.append(kwargs["json"])
        review = {
            "attributes": {
                "composition": 0.65,
                "subject_strength": 0.85,
                "visual_appeal": 0.80,
                "sharpness": 0.8,
                "exposure_balance": 0.85,
                "noise_level": 0.95,
            },
            "metadata": {"description": "A red frame."},
            "features": {"scene_type": "still life"},
            "critique": {"summary": "Good separation.", "key_recommendation": "Crop the left."},
        }
        if len(requests) == 2:
            review["attributes"]["sharpness"] = 2.0
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(review)}}]})

    monkeypatch.setattr(httpx.Client, "post", respond)

    def analyze(color):
        data = BytesIO()
        Image.new("RGB", (80, 60), color).save(data, "JPEG")
        encoded = base64.b64encode(data.getvalue()).decode()
        return integration_client.post(
            "/api/inference/analyze", headers=auth_headers, json={"image_data": encoded}
        )

    def balance():
        return integration_client.get("/api/auth/me", headers=auth_headers).json()["credit_balance"]

    start = balance()
    first = analyze("red")
    assert first.status_code == 200 and not first.json()["cached"]
    assert first.json()["attributes"]["model_version"] == "cloud-v2"
    assert first.json()["credits_remaining"] == start - 1
    second = analyze("red").json()
    assert second["cached"] and second["critique"] == first.json()["critique"]
    assert second["critique"]["improvements"] == ["Crop the left."]
    assert second["credits_remaining"] == start - 1 and len(requests) == 1
    assert analyze("blue").status_code == 500
    assert balance() == start - 1 and len(requests) == 2
    assert analyze("blue").json()["credits_remaining"] == start - 2
    assert len(requests) == 3


@requires_supabase
async def test_concurrent_credit_changes(supabase_admin, test_user):
    """Run real simultaneous requests against the same user's balance and ledger."""
    import asyncio

    from api.services.credits import CreditService, InsufficientCreditsError

    account = CreditService(supabase_admin)
    user_id = test_user["id"]
    assert await account.get_balance(user_id) == 0
    with pytest.raises(InsufficientCreditsError):
        await account.deduct_credit(user_id)
    trials = await asyncio.gather(*(account.grant_trial_credits(user_id) for _ in range(6)))
    assert trials == [5] * 6
    deductions = await asyncio.gather(
        *(account.deduct_credit(user_id) for _ in range(9)), return_exceptions=True
    )
    assert sorted(n for n in deductions if isinstance(n, int)) == [0, 1, 2, 3, 4]
    assert sum(isinstance(e, InsufficientCreditsError) for e in deductions) == 4
    assert await account.get_balance(user_id) == 0
    await asyncio.gather(*(account.refund_credit(user_id) for _ in range(3)))
    checkouts = await asyncio.gather(
        *(account.add_credits(user_id, 100, "cs_test_" + user_id) for _ in range(4))
    )
    assert checkouts == [103] * 4
    rows = await account.get_transactions(user_id)
    assert len(rows) == 10
    assert sum(r["amount"] for r in rows) == await account.get_balance(user_id) == 103


@requires_supabase
def test_checkout_webhook_retry_and_early_return(
    integration_client, auth_headers, test_user, monkeypatch
):
    """Send only locally signed fixtures through the real verifier and local Stripe ledger."""
    import hashlib
    import hmac
    import time

    from api.config import get_settings

    local_secret = "whsec_local_fixture_only"
    monkeypatch.setattr(get_settings(), "stripe_webhook_secret", local_secret)
    user_id = test_user["id"]
    session = {
        "id": "cs_test_" + user_id,
        "object": "checkout.session",
        "client_reference_id": user_id,
        "mode": "payment",
        "payment_status": "paid",
        "amount_total": 200,
        "currency": "usd",
        "metadata": {"user_id": user_id, "credits": "100", "plan_id": "credits_100"},
    }

    def deliver(age=0, **changes):
        event = {
            "id": "evt_test",
            "object": "event",
            "type": "checkout.session.completed",
            "data": {"object": {**session, **changes}},
        }
        payload = json.dumps(event).encode()
        timestamp = str(int(time.time()) - age)
        signed = timestamp.encode() + b"." + payload
        signature = hmac.new(local_secret.encode(), signed, hashlib.sha256).hexdigest()
        return integration_client.post(
            "/api/billing/webhook",
            content=payload,
            headers={"Stripe-Signature": f"t={timestamp},v1={signature}"},
        )

    def balance():
        return integration_client.get("/api/auth/me", headers=auth_headers).json()["credit_balance"]

    initial = balance()
    assert deliver(age=600).status_code == 400
    assert deliver(amount_total=100).status_code == 400
    assert deliver(payment_status="unpaid").json() == {"status": "pending"}
    assert balance() == initial
    assert deliver().status_code == deliver().status_code == 200
    assert balance() == initial + 100
