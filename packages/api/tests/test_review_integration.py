"""Verify the hosted cache and credit transaction against local Postgres."""

import base64
import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from postgrest.exceptions import APIError

from .conftest_integration import requires_supabase

pytest_plugins = ["tests.conftest_integration"]
pytestmark = requires_supabase


@pytest.mark.parametrize("first", ["metadata", "direct", "analyze", "photo"])
def test_routes_share_complete_review(
    integration_client,
    auth_headers,
    mock_openrouter,
    sample_jpeg_bytes,
    cleanup_storage,
    first,
):
    client = integration_client
    assert client.get("/api/auth/me", headers=auth_headers).json()["credit_balance"] == 5
    uploaded = client.post(
        "/api/photos/upload",
        headers=auth_headers,
        files={"file": ("sample.jpg", sample_jpeg_bytes, "image/jpeg")},
    )
    photo_id = uploaded.json()["id"]
    body = {"image_data": base64.b64encode(sample_jpeg_bytes).decode()}
    routes = {
        "metadata": "/api/inference/metadata",
        "direct": "/api/photos/score-direct",
        "analyze": "/api/inference/analyze",
        "photo": f"/api/photos/{photo_id}/score",
    }
    results = {}
    for key in [first, *(name for name in routes if name != first)]:
        response = client.post(
            routes[key], headers=auth_headers, json=None if key == "photo" else body
        )
        assert response.status_code == 200
        result = results[key] = response.json()
        assert result["credits_remaining"] == 4
        if key != "photo":
            assert result["cached"] is (key != first)

    photo = client.get(f"/api/photos/{photo_id}", headers=auth_headers).json()
    assert (
        results["metadata"]["description"]
        == results["direct"]["description"]
        == photo["description"]
    )
    assert results["analyze"]["critique"]["explanation"] == photo["explanation"]
    assert results["direct"]["final_score"] == results["photo"]["final_score"]
    assert photo["location_country"] == "Test Country"
    assert photo["scene_type"] == "landscape"
    assert photo["lighting"] == "golden_hour"
    assert photo["subject_position"] == "center"
    mock_openrouter.assert_called_once_with(sample_jpeg_bytes)


def test_simultaneous_requests_share_one_credit(
    integration_client, auth_headers, mock_openrouter, sample_jpeg_bytes, supabase_admin, test_user
):
    client = integration_client
    client.get("/api/auth/me", headers=auth_headers)
    supabase_admin.table("credits").update({"balance": 1}).eq("user_id", test_user["id"]).execute()
    entered, finish = Event(), Event()

    def wait_for_second_request(_image):
        entered.set()
        assert finish.wait(15)
        return mock_openrouter.return_value

    mock_openrouter.side_effect = wait_for_second_request
    body = {"image_data": base64.b64encode(sample_jpeg_bytes).decode()}
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(client.post, "/api/inference/analyze", headers=auth_headers, json=body)
        try:
            assert entered.wait(10)
            duplicate = client.post("/api/photos/score-direct", headers=auth_headers, json=body)
            assert duplicate.status_code == 409
            other = client.post(
                "/api/inference/analyze",
                headers=auth_headers,
                json={**body, "image_hash": "b" * 64},
            )
            assert other.status_code == 409
            assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 1
        finally:
            finish.set()
        assert first.result().json()["credits_remaining"] == 0

    retry = client.post("/api/photos/score-direct", headers=auth_headers, json=body)
    assert retry.json()["cached"] and retry.json()["credits_remaining"] == 0
    mock_openrouter.assert_called_once()
    history = client.get("/api/billing/transactions", headers=auth_headers).json()["transactions"]
    assert [row["type"] for row in history].count("inference") == 1


def test_failed_cache_write_rolls_back_and_stale_owner_cannot_finish(
    integration_client, auth_headers, supabase_admin, test_user
):
    db = supabase_admin
    integration_client.get("/api/auth/me", headers=auth_headers)
    user_id = test_user["id"]
    digest = "d" * 64
    expired = str(uuid.uuid4())
    db.table("photo_review_claims").insert(
        {
            "user_id": user_id,
            "image_hash": digest,
            "request_id": expired,
            "expires_at": "2021-01-01T00:00:00Z",
        }
    ).execute()
    params = {"p_user_id": user_id, "p_image_hash": digest, "p_request_id": str(uuid.uuid4())}
    assert db.rpc("photo_review", params).execute().data["state"] == "claimed"
    incomplete = {"attributes": {}, "metadata": {}}  # Missing required features.
    late = {**params, "p_request_id": expired, "p_result": incomplete}
    assert db.rpc("photo_review", late).execute().data["state"] == "stale"
    with pytest.raises(APIError) as error:
        db.rpc("photo_review", {**params, "p_result": incomplete}).execute()
    assert error.value.code == "23502"
    for table in ("inference_cache", "metadata_cache", "features_cache"):
        assert db.table(table).select("*").eq("user_id", user_id).execute().data == []
    assert db.table("credits").select("balance").eq("user_id", user_id).single().execute().data == {
        "balance": 5
    }


def test_metadata_only_legacy_entry_is_free(
    integration_client, auth_headers, supabase_admin, test_user, sample_jpeg_bytes, mock_openrouter
):
    supabase_admin.table("metadata_cache").insert(
        {
            "user_id": test_user["id"],
            "image_hash": hashlib.sha256(sample_jpeg_bytes).hexdigest(),
            "metadata": {"description": "Historical caption"},
        }
    ).execute()
    response = integration_client.post(
        "/api/inference/metadata",
        headers=auth_headers,
        json={"image_data": base64.b64encode(sample_jpeg_bytes).decode()},
    )
    assert response.json()["description"] == "Historical caption"
    assert response.json()["cached"]
    mock_openrouter.assert_not_called()


def test_rescore_skips_incomplete_rows_and_only_persists_requested_scores(
    integration_client,
    auth_headers,
    mock_openrouter,
    supabase_admin,
    test_user,
):
    client = integration_client
    owner = test_user["id"]
    client.get("/api/auth/me", headers=auth_headers)
    attributes = {
        "composition": 0.95,
        "subject_strength": 0.65,
        "visual_appeal": 0.5,
        "sharpness": 0.5,
        "exposure_balance": 0.4,
        "noise_level": 0.3,
    }
    ids = [str(uuid.uuid4()) for _ in range(1001)]
    rows = [
        {
            "id": key,
            "user_id": owner,
            "storage_path": f"{owner}/{key}.jpg",
            "final_score": 64,
            "model_scores": attributes if i else {"qwen_aesthetic": 0.75},
        }
        for i, key in enumerate(ids)
    ]
    supabase_admin.table("scored_photos").insert(rows).execute()

    def rescore(**kwargs):
        return client.post("/api/photos/rescore", headers=auth_headers, json=kwargs)

    def saved(key):
        return (
            supabase_admin.table("scored_photos")
            .select("final_score")
            .eq("id", key)
            .single()
            .execute()
            .data["final_score"]
        )

    assert rescore(weights={"aesthetic_weight": 1, "technical_weight": 1}).status_code == 422
    assert (
        rescore(weights={"sharpness": 0, "noise_level": 0, "exposure_balance": 0}).status_code
        == 422
    )
    assert rescore(photo_ids=[], persist=True).json()["total_rescored"] == 0
    batch = rescore(weights={"aesthetic_weight": 0, "technical_weight": 1}).json()
    assert batch["total_rescored"] == 1000 and batch["skipped"] == 1
    assert {row["id"] for row in batch["photos"]} == set(ids[1:])
    assert {row["final_score"] for row in batch["photos"]} == {41.5}
    assert saved(ids[1]) == 64
    updated = rescore(
        photo_ids=ids[:2],
        persist=True,
        weights={
            "aesthetic_weight": 1,
            "technical_weight": 0,
            "composition": 1,
            "subject_strength": 1,
            "visual_appeal": 1,
        },
    ).json()
    assert updated["persisted"] and updated["skipped"] == 1
    assert updated["total_rescored"] == 1
    assert saved(ids[0]) == saved(ids[2]) == 64
    assert saved(ids[1]) == 70
    mock_openrouter.assert_not_called()
    assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 5


def test_owned_photo_redirects_and_feedback_refresh(
    integration_client,
    auth_headers,
    mock_openrouter,
    sample_jpeg_bytes,
    cleanup_storage,
):
    client = integration_client
    client.get("/api/auth/me", headers=auth_headers)
    added = client.post(
        "/api/photos/upload",
        headers=auth_headers,
        files={"file": ("test.jpg", sample_jpeg_bytes, "image/jpeg")},
    ).json()
    path = added["storage_path"]
    base = "/api/photos/" + added["id"]
    for url in (base + "/image", "/api/photos/serve/" + path, "/photos/" + path):
        redirect = client.get(url, headers=auth_headers, follow_redirects=False)
        assert redirect.status_code == 302
        assert "/object/sign/photos/" + path in redirect.headers["location"]
    assert client.post(base + "/score", headers=auth_headers).status_code == 200
    updated = client.post("/api/photos/regenerate-all", headers=auth_headers)
    assert updated.json()["updated"] == 1
    assert mock_openrouter.call_count == 2


def test_smoke_checks_are_read_only(integration_client, test_user_token, mock_openrouter):
    from .ux_smoke_test import run_checks

    assert run_checks(integration_client, test_user_token, None, False) == 0
    mock_openrouter.assert_not_called()
