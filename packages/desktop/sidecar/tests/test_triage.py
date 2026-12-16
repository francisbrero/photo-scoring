"""Desktop shortlist, contact-sheet mapping, cancellation and non-destructive copy."""

import asyncio
import threading
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi import BackgroundTasks, HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from handlers import triage
from photo_score.storage.cache import Cache
from server import app

BASE = "/api/triage"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    folder = tmp_path / "frames"
    folder.mkdir()
    for i in range(22):
        Image.new("RGB", (30, 20), (10 * i, 50, 20)).save(folder / f"photo-{i:02}.png")
    cache = Cache(tmp_path / "cache.db")
    monkeypatch.setattr(triage, "Cache", lambda: cache)
    monkeypatch.setattr(triage, "_triage_jobs", {})
    monkeypatch.setattr(triage, "get_auth_token", lambda: "test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    return folder


def test_favorites_verify_original_and_keep_destination(folder, tmp_path):
    client = TestClient(app)
    dest = tmp_path / "shortlist"
    original = client.get(
        "/api/photos/discover", params={"directory": str(folder)}
    ).json()["images"][0]
    name = original["relative_path"]
    body = {
        "directory": str(folder),
        "destination": str(dest),
        "selected": {name: original["image_id"]},
    }
    for _ in range(2):
        assert client.post("/api/photos/copy", json=body).json()["copied"] == 1
    assert sorted(p.name for p in dest.iterdir()) == ["photo-00.png", "photo-00_1.png"]
    (folder / name).write_bytes(b"replaced")
    assert client.post("/api/photos/copy", json=body).status_code == 409
    assert len(list(dest.iterdir())) == 2
    assert (dest / name).read_bytes() != b"replaced"
    body["selected"] = {"../shortlist/" + name: original["image_id"]}
    assert client.post("/api/photos/copy", json=body).status_code == 400


@pytest.mark.parametrize("restart", [False, True])
def test_cli_shortlist_export_uses_discovery_and_verified_bytes(
    folder, tmp_path, restart
):
    client = TestClient(app)
    original = folder / "photo-01.png"
    album = tmp_path / "shortlist"
    keys = tmp_path / "keepers"
    dest = tmp_path / "copies"
    album.mkdir()
    keys.mkdir()
    (keys / "reference.png").write_bytes(original.read_bytes())
    link = album / "001.png"
    try:
        link.symlink_to(original)
        (album / "hidden").symlink_to(folder, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Cannot create test links here: {exc}")
    config = {"directory": str(album), "keeper_folder": str(keys), "target": "1"}
    job = client.post(BASE + "/start", json=config).json()["job_id"]
    route = f"{BASE}/{job}/copy-reviewed"
    digest = triage.discover_images(album)[0].image_id
    body = {
        "directory": str(album),
        "keeper_folder": str(keys),
        "destination": str(dest),
        "selected": {link.name: digest},
    }
    assert client.post(route, json=body).status_code == 409
    assert client.get(f"{BASE}/{job}/results").status_code == 200
    if restart:
        triage._triage_jobs.clear()
    # A new, earlier duplicate must not replace the path the user checked.
    # An unrelated broken link must not prevent copying other originals.
    (album / "000.png").symlink_to(original)
    (album / "gone.png").symlink_to(folder / "removed.png")
    # Arbitrary favorites retain their original containment check.
    assert client.post("/api/photos/copy", json=body).status_code == 400
    for path in (str(original), "../frames/photo-01.png", "hidden/photo-01.png"):
        invalid = {**body, "selected": {link.name: digest, path: digest}}
        assert client.post(route, json=invalid).status_code == 409
    nested = {**body, "destination": str(keys / "more")}
    assert client.post(route, json=nested).status_code == 400
    assert not dest.exists() and not (keys / "more").exists()
    assert client.post(route, json=body).json()["copied"] == 1
    copied = dest / link.name
    assert not copied.is_symlink() and copied.read_bytes() == original.read_bytes()
    link.unlink()
    link.symlink_to(folder / "photo-02.png")
    assert client.post(route, json=body).status_code == 409
    assert list(dest.iterdir()) == [copied]
    assert copied.read_bytes() == original.read_bytes()


def test_local_selection_and_copy_only_checked(folder, tmp_path):
    (folder / "duplicate.png").write_bytes((folder / "photo-01.png").read_bytes())
    client = TestClient(app)
    with (
        patch.object(httpx.AsyncClient, "post", side_effect=AssertionError),
        patch.object(
            httpx.Client, "post", side_effect=AssertionError, autospec=True
        ) as post,
    ):
        # The Starlette client uses httpx.Client.post too, so call its transport directly.
        result = client.request(
            "POST", BASE + "/start", json={"directory": str(folder), "target": "3"}
        )
        post.assert_not_called()
    assert result.status_code == 200 and result.json()["photo_count"] == 22
    url = BASE + "/" + result.json()["job_id"]
    assert client.get(url + "/status").json()["status"] == "completed"
    choices = client.get(url + "/results").json()["selected_photos"]
    assert len(choices) == 3 and all(c["thumbnail"] for c in choices)
    assert triage.Cache().get_stats()["total_entries"] == 22
    pick = choices[-1]
    dest = tmp_path / "keepers + recent"
    dest.mkdir()
    existing = dest / pick["filename"]
    existing.write_text("untouched")
    cp = client.post(
        url + "/copy-selected",
        params={"destination": str(dest)},
        json=[pick["image_id"]],
    )
    assert cp.json()["copied"] == 1
    assert existing.read_text() == "untouched"
    assert (dest / f"{existing.stem}_1.png").read_bytes() == Path(
        pick["file_path"]
    ).read_bytes()
    assert client.delete(url).status_code == 200
    assert client.get(url + "/results").status_code == 404


@pytest.mark.parametrize("mode", ["account", "openrouter"])
def test_match_sheet_labels_including_two_digit_columns_and_last_row(folder, mode):
    client = TestClient(app)
    response = httpx.Response(200, json={"coordinates": [[0, 9], [1, 1], [9, 9]]})
    with (
        patch.object(httpx.AsyncClient, "post", return_value=response) as cloud,
        patch.object(
            triage.TriageSelector, "_query_model", return_value={"A10", "B2"}
        ) as byok,
    ):
        job = client.post(
            BASE + "/start",
            json={"directory": str(folder), "mode": mode, "passes": 1, "target": "2"},
        ).json()
    if mode == "account":
        cloud.assert_awaited_once()
        assert cloud.call_args.args[0].endswith("/api/triage/analyze-grid")
        assert cloud.call_args.kwargs["json"]["photo_count"] == 22
        byok.assert_not_called()
    else:
        cloud.assert_not_awaited()
        assert byok.call_count == 2
    response = client.get(f"{BASE}/{job['job_id']}/results").json()
    assert response["remaining_photos"] == []
    assert [photo["filename"] for photo in response["selected_photos"]] == [
        "photo-09.png",
        "photo-21.png",
    ]


def test_no_fallback_to_second_payment_method(folder):
    client = TestClient(app)
    with (
        patch.object(httpx.AsyncClient, "post", return_value=httpx.Response(402)),
        patch.object(triage.TriageSelector, "_query_model") as byok,
    ):
        job = client.post(
            BASE + "/start", json={"directory": str(folder), "mode": "account"}
        ).json()
    byok.assert_not_called()
    status = client.get(f"{BASE}/{job['job_id']}/status").json()
    assert status["status"] == "failed"
    assert "Insufficient credits" in status["error_message"]


@pytest.mark.asyncio
async def test_cancellation_stops_before_processing(folder):
    tasks = BackgroundTasks()
    response = await triage.start_triage(
        triage.TriageConfig(directory=str(folder)), tasks
    )
    await triage.cancel_triage(response.job_id)
    await tasks()
    assert triage.Cache().get_stats()["total_entries"] == 0


@pytest.mark.asyncio
async def test_resume_only_offers_live_or_unread_jobs_without_revealing_scores(folder):
    assert await triage.active_triage() is None
    tasks = BackgroundTasks()
    request = triage.TriageConfig(
        directory=str(folder), target="25%", group_similar=True
    )
    job = await triage.start_triage(request, tasks)
    live = await triage.active_triage()
    assert live["job_id"] == job.job_id and live["config"] == request
    assert live["photo_count"] == 22 and live["keeper_count"] == 0
    await tasks()
    assert await triage.active_triage() == live
    assert not triage.Cache().has_baseline(live["collection_id"])
    result = await triage.get_triage_results(job.job_id, False)
    assert result.final_selected == 5
    assert await triage.active_triage() is None
    assert await triage.active_triage("old") is None
    assert await triage.active_triage(job.job_id) == live
    await triage.cancel_triage(job.job_id)
    assert await triage.active_triage(job.job_id) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("replace", [False, True])
async def test_cancelled_or_replaced_result_does_not_count_as_seen(folder, replace):
    config = triage.TriageConfig(directory=str(folder))
    tasks = BackgroundTasks()
    job = await triage.start_triage(config, tasks)
    await tasks()
    first = triage._triage_jobs[job.job_id]
    key = triage.collection_id(first.records)
    started = threading.Event()
    release = threading.Event()
    prepare = triage._result_photos

    def blocked(*args):
        started.set()
        assert release.wait(5)
        return prepare(*args)

    with patch.object(triage, "_result_photos", side_effect=blocked):
        pending = asyncio.create_task(triage.get_triage_results(job.job_id, False))
        try:
            assert await asyncio.to_thread(started.wait, 5)
            if replace:
                await triage.start_triage(config, BackgroundTasks())
            else:
                await triage.cancel_triage(job.job_id)
        finally:
            release.set()
        with pytest.raises(HTTPException) as exc:
            await pending
        assert exc.value.status_code == 404
    assert not triage.Cache().has_baseline(key)
