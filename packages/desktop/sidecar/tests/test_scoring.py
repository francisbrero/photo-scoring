"""Offline and hosted desktop scoring use independent cache identities."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from handlers import inference
from photo_score.storage.cache import Cache
from server import app


def test_desktop_scoring(tmp_path, monkeypatch):
    photo = tmp_path / "frame.jpg"
    Image.new("RGB", (240, 180), "gray").save(photo)
    cache = Cache(tmp_path / "scores.db")
    monkeypatch.setattr(inference, "Cache", lambda: cache)
    monkeypatch.setattr(inference, "get_auth_token", lambda: None)
    cloud = AsyncMock()
    monkeypatch.setattr(inference, "cloud_score_image", cloud)
    client = TestClient(app)
    prefix = "/api/inference/"
    request = {"image_path": str(photo)}
    first = client.post(prefix + "quick-score", json=request)
    assert first.status_code == 200
    assert first.json()["attributes"]["model_name"] == "local/pillow"
    assert not first.json()["cached"]
    assert client.post(prefix + "quick-score", json=request).json()["cached"]
    assert client.post(prefix + "score", json=request).status_code == 401
    cloud.assert_not_awaited()

    monkeypatch.setattr(inference, "get_auth_token", lambda: "session")
    cloud.return_value = {
        "attributes": {
            "composition": 0.8,
            "subject_strength": 0.75,
            "visual_appeal": 0.9,
            "sharpness": 0.8,
            "exposure_balance": 0.8,
            "noise_level": 0.7,
        },
        "critique": {"explanation": "Test review", "improvements": ["Crop"]},
    }
    assert client.post(prefix + "score", json=request).status_code == 200
    second = client.post(prefix + "score", json=request).json()
    cloud.assert_awaited_once()
    assert second["cached"] and second["explanation"] == "Test review"
    batch = client.post(
        prefix + "cached-scores", json={"image_paths": [str(photo)], "backend": "quick"}
    ).json()
    assert batch["scores"][str(photo)]["explanation"] == first.json()["explanation"]
    assert (
        cache.list_unsynced_attributes(
            model_name=inference.CLOUD_MODEL_NAME,
            model_version=inference.CLOUD_MODEL_VERSION,
        )[0].model_name
        == "google/gemini-3.1-flash-lite"
    )


def test_direct_openrouter_reuses_cli_cache_without_account(tmp_path, monkeypatch):
    photo = tmp_path / "frame.png"
    Image.new("RGB", (240, 180), "gray").save(photo)
    cache = Cache(tmp_path / "scores.db")
    monkeypatch.setattr(inference, "Cache", lambda: cache)
    monkeypatch.setattr(inference, "get_auth_token", lambda: None)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    client = TestClient(app)
    prefix = "/api/inference/"
    request = {"image_path": str(photo)}
    response = {
        "composition": 0.8,
        "subject_strength": 0.75,
        "visual_appeal": 0.9,
        "sharpness": 0.8,
        "exposure_balance": 0.8,
        "noise_level": 0.7,
        "description": "Grey frame",
        "critique": "Clean lines",
        "tip": "Crop",
    }
    with patch.object(
        inference.OpenRouterClient, "call_api", return_value=response
    ) as call:
        assert client.post(prefix + "openrouter-score", json=request).status_code == 401
        call.assert_not_called()
        monkeypatch.setenv("OPENROUTER_API_KEY", "example-key")
        first = client.post(prefix + "openrouter-score", json=request)
        assert first.status_code == 200 and not first.json()["cached"]
        monkeypatch.delenv("OPENROUTER_API_KEY")
        second = client.post(prefix + "openrouter-score", json=request).json()
        assert second["cached"] and second["explanation"] == "Clean lines"
        assert second["improvements"] == ["Crop"]
        assert second["attributes"]["model_version"] == inference.CLI_REVISION
        call.assert_called_once()
    for mode in ("quick", "cloud", "openrouter"):
        batch = client.post(
            prefix + "cached-scores",
            json={"image_paths": [str(photo)], "backend": mode},
        ).json()
        assert batch["scores"][str(photo)] == (second if mode == "openrouter" else None)


@pytest.mark.parametrize("backend", ["local", "openrouter"])
def test_complete_review_without_normalized_row(tmp_path, monkeypatch, backend):
    photo = tmp_path / "frame.png"
    Image.new("RGB", (28, 28), "gray").save(photo)
    cache = Cache(tmp_path / "scores.db")
    monkeypatch.setattr(inference, "Cache", lambda: cache)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    name, version = (
        (inference.local_ai.model_name, inference.local_ai.model_version)
        if backend == "local"
        else (inference.DEFAULT_VISION_MODEL, inference.CLI_REVISION)
    )
    key = inference.compute_image_id(photo), name, version
    cache.store_inference(
        *key,
        {
            "composition": 0.8,
            "subject_strength": 0.75,
            "visual_appeal": 0.9,
            "sharpness": 0.8,
            "exposure_balance": 0.8,
            "noise_level": 0.7,
            "description": "Grey frame",
            "critique": "Clean lines",
            "tip": "Crop",
        },
    )
    original = cache.get_inference(*key)
    client = TestClient(app)
    prefix = "/api/inference/"
    request = {"image_path": str(photo)}
    with (
        patch.object(inference.local_ai, "analyze_photo", side_effect=AssertionError),
        patch.object(
            inference.OpenRouterClient, "call_api", side_effect=AssertionError
        ),
    ):
        batch = client.post(
            prefix + "cached-scores",
            json={"image_paths": [str(photo)], "backend": backend},
        ).json()
        cached = batch["scores"][str(photo)]
        assert cached["cached"] and cached["explanation"] == "Clean lines"
        assert cached["attributes"]["model_version"] == version
        assert not cache.has_attributes(*key)
        rescore = client.post(prefix + "rescore?backend=" + backend, json=request)
        assert rescore.json() == cached
        assert not cache.has_attributes(*key)
        assert client.post(prefix + backend + "-score", json=request).json() == cached
        assert cache.get_inference(*key) == original


def test_broken_paid_review_never_starts_another_request(tmp_path, monkeypatch):
    photo = tmp_path / "frame.png"
    Image.new("RGB", (28, 28), "gray").save(photo)
    cache = Cache(tmp_path / "scores.db")
    monkeypatch.setattr(inference, "Cache", lambda: cache)
    monkeypatch.setenv("OPENROUTER_API_KEY", "unused")
    cache.store_inference(
        inference.compute_image_id(photo),
        inference.DEFAULT_VISION_MODEL,
        inference.CLI_REVISION,
        {"description": "Partial"},
    )
    with patch.object(
        inference.OpenRouterClient, "call_api", side_effect=AssertionError
    ):
        response = TestClient(app).post(
            "/api/inference/openrouter-score", json={"image_path": str(photo)}
        )
    assert response.status_code == 422
    assert "No new review requested" in response.json()["detail"]


def test_cloud_preview_has_no_exif(tmp_path):
    import base64
    from io import BytesIO

    from handlers.cloud_client import _encode_preview

    photo = tmp_path / "frame.jpg"
    exif = Image.Exif()
    exif[274] = 6
    exif[271] = "Example camera"
    Image.new("RGB", (2400, 1200), "blue").save(photo, exif=exif)
    with Image.open(BytesIO(base64.b64decode(_encode_preview(str(photo))))) as preview:
        assert preview.size == (1024, 2048)
        assert not preview.getexif()


def test_desktop_session_and_rotated_previews(tmp_path, monkeypatch):
    import server

    monkeypatch.setattr(server, "_token", "session-only")
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/api/photos/discover").status_code == 403
    client.headers["x-photo-score-token"] = "wrong-token"
    assert client.get("/api/photos/discover").status_code == 403
    client.headers["x-photo-score-token"] = "session-only"
    photo = tmp_path / "rotated.jpg"
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (200, 100), "green").save(photo, exif=exif)
    for endpoint, key in [("thumbnail", "size"), ("full", "max_size")]:
        result = client.get(
            "/api/photos/" + endpoint, params={"path": str(photo), key: 100}
        )
        assert result.status_code == 200
        assert (result.json()["width"], result.json()["height"]) == (50, 100)


def test_preview_is_a_resized_private_jpeg(tmp_path):
    from io import BytesIO

    photo = tmp_path / "large.png"
    Image.new("RGBA", (640, 320), "green").save(photo)
    response = TestClient(app).get(
        "/api/photos/preview", params={"path": str(photo), "size": 160}
    )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    with Image.open(BytesIO(response.content)) as preview:
        assert preview.format == "JPEG"
        assert preview.size == (160, 80)
        assert not preview.getexif()


def test_mpo_jpeg_reduces_preview_decode_but_keeps_detail_pixels(tmp_path, monkeypatch):
    from base64 import b64decode
    from io import BytesIO

    from handlers import photos, triage
    from photo_score.ingestion.discover import image_record

    photo = tmp_path / "camera.JPG"
    exif = Image.Exif()
    exif[274] = 6
    exif[315] = "private author"
    Image.new("RGB", (2400, 1600), "blue").save(
        photo,
        format="MPO",
        save_all=True,
        append_images=[Image.new("RGB", (600, 400), "red")],
        exif=exif,
    )
    record = image_record(photo, photo.name)
    decoded = []
    prepare = photos.prepare_preview

    def observe(source):
        assert source.format == "MPO"
        decoded.append(source.size)
        return prepare(source)

    monkeypatch.setattr(photos, "prepare_preview", observe)
    client = TestClient(app)
    args = {"path": str(photo), "image_id": record.image_id}
    preview = client.get("/api/photos/preview", params={**args, "size": 640})
    thumbnail = client.get("/api/photos/thumbnail", params={**args, "size": 160})
    job = triage.Job(
        config=triage.TriageConfig(directory=str(tmp_path)),
        records=[record],
        target=1,
        scopes=[],
        picks=[record],
    )
    inline = triage._result_photos(job, thumbnails=True)[0].thumbnail
    for data, size in [
        (preview.content, (427, 640)),
        (b64decode(thumbnail.json()["data"]), (107, 160)),
        (b64decode(inline), (427, 640)),
    ]:
        with Image.open(BytesIO(data)) as frame:
            assert frame.size == size
            assert frame.getpixel((0, 0))[2] > 245
            assert not frame.getexif()
    client.get(
        "/api/photos/detail",
        params={**args, "x": 0.5, "y": 0.5, "width": 80, "height": 80},
    ).raise_for_status()
    assert decoded == [(1200, 800), (300, 200), (1200, 800), (2400, 1600)]


def test_detail_preserves_oriented_pixels_and_checks_content(tmp_path):
    from io import BytesIO

    from PIL import ImageOps

    from photo_score.ingestion.discover import compute_image_id

    client = TestClient(app)
    photo = tmp_path / "detail.jpg"
    exif = Image.Exif()
    exif[274] = 6
    exif[315] = "private author"
    frame = Image.effect_mandelbrot((800, 500), (-2, -1, 1, 1), 100).convert("RGB")
    frame.save(photo, exif=exif)
    with Image.open(photo) as source:
        image = ImageOps.exif_transpose(source)
    assert image.size == (500, 800)
    url = "/api/photos/detail"
    params = {
        "path": str(photo),
        "image_id": compute_image_id(photo),
        "width": 80,
        "height": 100,
        "x": 0.5,
        "y": 0.5,
    }
    for point, bounds in [
        ({}, (210, 350, 290, 450)),
        ({"x": 0, "y": 1}, (0, 700, 80, 800)),
        ({"x": 0.75, "y": 0.25}, (335, 150, 415, 250)),
        ({"width": 2200, "height": 2100}, (0, 0, 500, 800)),
    ]:
        result = client.get(url, params={**params, **point})
        assert (
            result.status_code == 200 and result.headers["cache-control"] == "no-store"
        )
        with Image.open(BytesIO(result.content)) as actual:
            assert actual.format == "PNG" and not actual.getexif()
            assert actual.tobytes() == image.crop(bounds).tobytes()
    for bad in [{"image_id": ""}, {"width": 2401}, {"x": -0.5}, {"y": 2}]:
        assert client.get(url, params={**params, **bad}).status_code == 422
    Image.new("RGB", (800, 500)).save(photo)
    assert client.get(url, params=params).status_code == 409
