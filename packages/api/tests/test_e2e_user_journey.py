"""End-to-end account review against a disposable local Supabase project."""

from io import BytesIO

from .conftest_integration import requires_supabase

pytest_plugins = ["tests.conftest_integration"]


@requires_supabase
class TestFullUserJourney:
    def test_complete_user_journey(
        self,
        integration_client,
        auth_headers,
        test_user,
        sample_jpeg_bytes,
        cleanup_storage,
        mock_openrouter,
    ):
        email = test_user["email"]
        me_response = integration_client.get("/api/auth/me", headers=auth_headers)
        assert me_response.status_code == 200, f"Failed to get user info: {me_response.json()}"
        user_info = me_response.json()
        assert user_info["email"] == email
        assert user_info["credit_balance"] == 5, "New user should have 5 trial credits"

        # Step 2: Upload a photo
        upload_response = integration_client.post(
            "/api/photos/upload",
            headers=auth_headers,
            files={"file": ("landscape.jpg", BytesIO(sample_jpeg_bytes), "image/jpeg")},
        )
        assert upload_response.status_code == 200, f"Upload failed: {upload_response.json()}"
        upload_data = upload_response.json()
        photo_id = upload_data["id"]
        assert photo_id is not None
        assert "storage_path" in upload_data

        # Step 3: Score the photo
        score_response = integration_client.post(
            f"/api/photos/{photo_id}/score", headers=auth_headers
        )
        assert score_response.status_code == 200, f"Scoring failed: {score_response.json()}"
        score_data = score_response.json()

        # Verify scores are present
        assert score_data["final_score"] is not None
        assert 0 <= score_data["final_score"] <= 100
        assert score_data["aesthetic_score"] is not None
        assert score_data["technical_score"] is not None
        assert score_data["credits_remaining"] == 4  # 5 - 1 = 4

        # Step 4: View the scored photo
        photo_response = integration_client.get(f"/api/photos/{photo_id}", headers=auth_headers)
        assert photo_response.status_code == 200, f"Get photo failed: {photo_response.json()}"
        photo_data = photo_response.json()

        # Verify all expected fields are present
        assert photo_data["id"] == photo_id
        assert photo_data["final_score"] is not None
        assert photo_data["aesthetic_score"] is not None
        assert photo_data["technical_score"] is not None
        assert photo_data["image_url"] is not None  # Signed URL for display
        assert photo_data["explanation"] is not None
        assert photo_data["improvements"] is not None

        # Verify features were extracted and stored
        assert (
            photo_data.get("features_json") is not None or photo_data.get("scene_type") is not None
        )

        # Step 5: Regenerate explanation
        regen_response = integration_client.post(
            f"/api/photos/{photo_id}/regenerate", headers=auth_headers
        )
        assert regen_response.status_code == 200, f"Regenerate failed: {regen_response.json()}"

        # Verify explanation was updated
        updated_photo = integration_client.get(
            f"/api/photos/{photo_id}", headers=auth_headers
        ).json()
        assert updated_photo["explanation"] is not None
        assert updated_photo["improvements"] is not None

        # Step 6: List all photos
        list_response = integration_client.get("/api/photos", headers=auth_headers)
        assert list_response.status_code == 200
        list_data = list_response.json()
        assert list_data["total"] >= 1
        assert len(list_data["photos"]) >= 1
        assert any(p["id"] == photo_id for p in list_data["photos"])

        # Step 7: Verify credit was deducted
        balance_response = integration_client.get("/api/billing/balance", headers=auth_headers)
        assert balance_response.status_code == 200
        assert balance_response.json()["balance"] == 4

        # Step 8: Verify transaction history
        tx_response = integration_client.get("/api/billing/transactions", headers=auth_headers)
        assert tx_response.status_code == 200
        transactions = tx_response.json()["transactions"]
        assert len(transactions) >= 2  # trial + inference

        # Check transaction types
        tx_types = [tx["type"] for tx in transactions]
        assert "trial" in tx_types
        assert "inference" in tx_types

        assert mock_openrouter.call_count == 2  # Initial review and explicit refresh.

    def test_cannot_score_without_credits(
        self,
        integration_client,
        auth_headers,
        test_user,
        sample_jpeg_bytes,
        cleanup_storage,
        supabase_admin,
        mock_openrouter,
    ):
        user_id = test_user["id"]
        integration_client.get("/api/auth/me", headers=auth_headers)

        # Set credits to 0
        supabase_admin.table("credits").update({"balance": 0}).eq("user_id", user_id).execute()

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

        mock_openrouter.assert_not_called()
