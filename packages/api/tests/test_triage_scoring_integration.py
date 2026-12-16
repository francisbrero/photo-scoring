"""Shortlisting must lead to a durable, reusable review on a fresh install."""

import uuid
from io import BytesIO
from unittest.mock import AsyncMock
from zipfile import ZipFile

import httpx
import pytest

from api.services.openrouter import InferenceError
from api.services.triage import TriageService

from .conftest_integration import LOCAL_SUPABASE_ANON_KEY, LOCAL_SUPABASE_URL, requires_supabase

pytest_plugins = ["tests.conftest_integration"]
pytestmark = requires_supabase


@pytest.mark.parametrize("source", ["storage", "multipart"])
def test_scored_selection_survives_temporary_cleanup(
    source,
    integration_client,
    auth_headers,
    test_user,
    supabase_admin,
    sample_jpeg_bytes,
    cleanup_storage,
    monkeypatch,
    mock_openrouter,
):
    client = integration_client
    user_id = test_user["id"]
    bucket = supabase_admin.storage.from_("photos")
    judges = AsyncMock(return_value={"A1", "A2"})
    monkeypatch.setattr(TriageService, "_query_model", judges)
    assert client.get("/api/auth/me", headers=auth_headers).json()["credit_balance"] == 5

    job_id = str(uuid.uuid4())
    config = {"target": "2", "criteria": "standout", "passes": 1}
    paths = []
    try:
        # Simulate the web upload with the ordinary user's token, including RLS.
        if source == "storage":
            files = []
            for index in range(3):
                path = f"triage/{user_id}/{job_id}/{index}.jpg"
                response = httpx.post(
                    f"{LOCAL_SUPABASE_URL}/storage/v1/object/photos/{path}",
                    headers={
                        **auth_headers,
                        "apikey": LOCAL_SUPABASE_ANON_KEY,
                        "content-type": "image/jpeg",
                    },
                    content=sample_jpeg_bytes,
                )
                assert response.status_code == 200
                paths.append(path)
                files.append(
                    {
                        "storage_path": path,
                        "original_name": "../summer.jpg",
                        "size": len(sample_jpeg_bytes),
                    }
                )
            start = client.post(
                "/api/triage/start-from-storage",
                headers=auth_headers,
                json={"job_id": job_id, "files": files, **config},
            )
        else:
            start = client.post(
                "/api/triage/start",
                headers=auth_headers,
                data=config,
                files=[("files", ("summer.jpg", sample_jpeg_bytes, "image/jpeg"))] * 3,
            )
            job_id = start.json()["job_id"]
            paths = [
                item["storage_path"]
                for item in supabase_admin.table("triage_photos")
                .select("storage_path")
                .eq("job_id", job_id)
                .order("input_index")
                .execute()
                .data
            ]
        assert start.status_code == 200
        assert start.json()["credits_deducted"] == 1
        base = f"/api/triage/{job_id}"
        status = client.get(f"{base}/status", headers=auth_headers).json()
        assert status["status"] == "completed", status["error_message"]
        assert judges.await_count == 2
        assert client.get("/api/triage/active", headers=auth_headers).json()["jobs"] == []
        recent = client.get("/api/triage/active?include_completed=true", headers=auth_headers)
        assert [j["job_id"] for j in recent.json()["jobs"]] == [job_id]
        if source == "storage":
            retry = client.post(
                "/api/triage/start-from-storage",
                headers=auth_headers,
                json={"job_id": job_id, "files": files, **config},
            )
            assert retry.status_code == 409
            assert judges.await_count == 2
            assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 4

        result = client.get(f"{base}/results", headers=auth_headers).json()
        selected = result["selected_photos"]
        assert len(selected) == 2
        assert [row["storage_path"] for row in selected] == paths[:2]
        assert all(item["thumbnail_url"] for item in selected)
        archive = client.get(f"{base}/download", headers=auth_headers)
        with ZipFile(BytesIO(archive.content)) as downloaded:
            assert downloaded.namelist() == ["summer.jpg", "summer (2).jpg"]
            assert downloaded.read("summer.jpg") == sample_jpeg_bytes

        def proceed(body):
            return client.post(f"{base}/proceed", headers=auth_headers, json=body)

        ids = [row["id"] for row in selected]
        unselected = (
            supabase_admin.table("triage_photos")
            .select("id")
            .eq("job_id", job_id)
            .eq("final_selected", False)
            .single()
            .execute()
            .data["id"]
        )
        assert proceed([]).status_code == 400
        assert proceed({"photo_ids": [ids[0], unselected]}).status_code == 404
        mock_openrouter.assert_not_called()
        if source == "multipart":
            mock_openrouter.side_effect = InferenceError("Busy", retryable=True)
            assert proceed(ids[:1]).status_code == 503
            assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 4
            mock_openrouter.side_effect = None
            mock_openrouter.reset_mock()

        assert proceed({"photo_ids": ids[:1]}).json()["credits_deducted"] == 1
        # The second selection has the same bytes. Retrying both is also free.
        assert proceed(ids[1:]).json()["credits_deducted"] == 0
        assert proceed(None).json() == {"scored_count": 2, "queued_count": 2, "credits_deducted": 0}
        mock_openrouter.assert_called_once_with(sample_jpeg_bytes)
        assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 3

        bucket.remove(paths)
        paths.clear()
        assert client.get(f"{base}/download", headers=auth_headers).status_code == 502
        library = client.get("/api/photos", headers=auth_headers).json()["photos"]
        assert len(library) == 1
        assert library[0]["final_score"] > 0
        path = library[0]["image_path"]
        assert path.startswith(f"{user_id}/")
        assert bucket.download(path) == sample_jpeg_bytes
    finally:
        if paths:
            bucket.remove(paths)


def test_invalid_photo_is_rejected_before_storing(integration_client, auth_headers):
    response = integration_client.post(
        "/api/photos/upload",
        headers=auth_headers,
        files={"file": ("invalid.jpg", b"no image", "image/jpeg")},
    )
    assert response.status_code == 400
    assert integration_client.get("/api/photos", headers=auth_headers).json()["photos"] == []


async def test_large_job_is_complete_and_can_only_be_claimed_once(
    integration_client,
    auth_headers,
    supabase_admin,
    test_user,
):
    db = supabase_admin
    job_id = str(uuid.uuid4())
    user_id = test_user["id"]
    db.table("triage_jobs").insert({"id": job_id, "user_id": user_id, "target": "10%"}).execute()
    service = TriageService(db)
    assert await service.claim_job(job_id, user_id)
    assert not await service.claim_job(job_id, user_id)
    db.table("triage_photos").insert(
        [
            {
                "job_id": job_id,
                "original_filename": f"{n}.jpg",
                "storage_path": f"triage/{user_id}/{job_id}/{n}.jpg",
                "input_index": n,
                "final_selected": n % 2 == 0,
            }
            for n in range(1001)
        ]
    ).execute()
    photos = await service.get_job_photos(job_id)
    assert len({photo["id"] for photo in photos}) == 1001
    assert [photo["input_index"] for photo in photos] == list(range(1001))
    selected = await service.get_job_photos(job_id, selected_only=True)
    assert len(selected) == 501
    assert [photo for photo in photos if photo["final_selected"]] == selected


def test_rejected_triage_does_not_consume_credits_or_leave_jobs(
    integration_client,
    auth_headers,
    supabase_admin,
    test_user,
):
    user_id = test_user["id"]
    job_id = str(uuid.uuid4())
    client = integration_client
    client.get("/api/auth/me", headers=auth_headers)
    prefix = f"triage/{user_id}/{job_id}/"

    def start(filename, target="10%"):
        return client.post(
            "/api/triage/start-from-storage",
            headers=auth_headers,
            json={
                "job_id": job_id,
                "target": target,
                "files": [
                    {"storage_path": prefix + filename, "original_name": "a.jpg", "size": 17}
                ],
            },
        )

    assert start("../a.jpg").status_code == 403
    assert start("a.jpg", "0%").status_code == 400
    assert client.get("/api/billing/balance", headers=auth_headers).json()["balance"] == 5
    supabase_admin.table("credits").update({"balance": 0}).eq("user_id", user_id).execute()
    assert start("a.jpg").status_code == 402
    assert not supabase_admin.table("triage_jobs").select("id").eq("id", job_id).execute().data
    assert (
        not supabase_admin.table("triage_photos").select("id").eq("job_id", job_id).execute().data
    )
