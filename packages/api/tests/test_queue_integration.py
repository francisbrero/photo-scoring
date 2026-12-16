"""Verify the compatibility queue with real credits, storage and worker claims."""

import base64
from concurrent.futures import ThreadPoolExecutor

import pytest

from api.services.openrouter import InferenceError

from .conftest_integration import INTERNAL_HEADERS, requires_supabase

pytest_plugins = ["tests.conftest_integration"]
pytestmark = requires_supabase


@pytest.fixture
def photo(integration_client, auth_headers, sample_jpeg_bytes, cleanup_storage, test_user):
    client = integration_client
    client.get("/api/auth/me", headers=auth_headers)
    result = client.post(
        "/api/photos/upload",
        headers=auth_headers,
        files={"file": ("sample.jpg", sample_jpeg_bytes, "image/jpeg")},
    )
    return {"user_id": test_user["id"], "photo_id": result.json()["id"]}


def test_background_review_uses_the_prepaid_credit_once(
    integration_client, auth_headers, photo, mock_openrouter, supabase_admin, sample_jpeg_bytes
):
    client = integration_client
    supabase_admin.table("credits").update({"balance": 1}).eq("user_id", photo["user_id"]).execute()
    base = "/api/photos/" + photo["photo_id"]
    result = client.post(base + "/score/queue", headers=auth_headers)
    assert result.status_code == 200 and result.json()["credits_remaining"] == 0
    assert client.get(base + "/status", headers=auth_headers).json()["status"] == "completed"
    saved = client.get(base, headers=auth_headers).json()
    assert saved["explanation"] and saved["scene_type"] == "landscape"
    review = client.post(
        "/api/photos/score-direct",
        headers=auth_headers,
        json={"image_data": base64.b64encode(sample_jpeg_bytes).decode()},
    )
    assert review.json()["cached"] and review.json()["credits_remaining"] == 0
    assert saved["explanation"] == review.json()["explanation"]
    mock_openrouter.assert_called_once_with(sample_jpeg_bytes)


def test_failed_job_refunds_once_and_can_be_requeued(
    integration_client, auth_headers, photo, mock_openrouter, supabase_admin
):
    client = integration_client
    base = "/api/photos/" + photo["photo_id"]
    mock_openrouter.side_effect = InferenceError("No review")
    first = client.post(base + "/score/queue", headers=auth_headers)
    failed = client.get(base + "/status", headers=auth_headers).json()
    assert failed["status"] == "failed" and failed["error_message"] == "No review"
    supabase_admin.rpc(
        "finish_queued_photo", {"p_job_id": first.json()["queue_id"], "p_error": "Repeated error"}
    ).execute()
    assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 5
    mock_openrouter.side_effect = None
    retry = client.post(base + "/score/queue", headers=auth_headers)
    assert first.json()["queue_id"] != retry.json()["queue_id"]
    assert client.get(base + "/status", headers=auth_headers).json()["status"] == "completed"
    assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 4


def test_duplicate_queue_submission_and_worker_delivery(
    integration_client,
    auth_headers,
    photo,
    mock_openrouter,
    supabase_admin,
):
    client = integration_client
    args = {"p_user_id": photo["user_id"], "p_photo_id": photo["photo_id"]}
    worker = "/api/photos/internal/process-queue"

    def enqueue(_):
        return supabase_admin.rpc("enqueue_photo", args).execute().data

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(enqueue, range(2)))
    assert {row["state"] for row in results} == {"busy", "queued"}
    job = next(row for row in results if row["state"] == "queued")
    body = {**photo, "queue_id": job["id"]}
    pending = client.get("/api/photos/" + photo["photo_id"] + "/status", headers=auth_headers)
    assert pending.json()["position"] == 1
    assert client.post(worker, headers=auth_headers, json=body).status_code == 401
    assert (
        client.post(worker, params={"x-internal-key": "local-test-worker"}, json=body).status_code
        == 401
    )

    def deliver(_):
        return client.post(worker, headers=INTERNAL_HEADERS, json=body).json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(deliver, range(2)))
    assert [row["success"] for row in attempts].count(True) == 1
    assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 4
    mock_openrouter.assert_called_once()


def test_queue_refunds_a_previously_cached_photo(
    integration_client, auth_headers, photo, mock_openrouter, sample_jpeg_bytes
):
    client = integration_client
    client.post(
        "/api/photos/score-direct",
        headers=auth_headers,
        json={"image_data": base64.b64encode(sample_jpeg_bytes).decode()},
    )
    base = "/api/photos/" + photo["photo_id"]
    assert client.post(base + "/score/queue", headers=auth_headers).status_code == 200
    assert client.get(base + "/status", headers=auth_headers).json()["status"] == "completed"
    assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 4
    mock_openrouter.assert_called_once()
