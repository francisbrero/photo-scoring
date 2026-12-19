"""Tests run on any platform without a model download or access to personal files."""

import sys
import weakref
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from PIL import Image
from typer.testing import CliRunner

from photo_score.cli import app
from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.inference.local import apple, curator
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.triage.selection import blend, keeper_ratings


def test_rank_blend_is_independent_of_scale_and_splits_ties_equally():
    first = {"a": 5.2, "b": 5.2, "c": 9.0}
    second = {"a": 99, "b": 25, "c": 10}
    scores = blend(first, second)
    assert scores == {"a": 43.75, "b": 31.25, "c": 75.0}
    assert scores == blend({"b": 1, "a": 1, "c": 2}, {"a": 3, "c": 1, "b": 2})
    assert blend({}, {}) == {}
    assert blend({"a": 87}, {"a": 65}) == {"a": 87}
    with pytest.raises(ValueError):
        blend(first, {"b": 25})


def test_unsupported_vision_never_falls_back_to_other_models(tmp_path):
    with (
        patch.object(apple, "available", return_value=False),
        pytest.raises(ModelNotAvailableError, match="macOS 15"),
    ):
        apple.assess(tmp_path / "test.jpg")


@pytest.mark.parametrize("succeeds", [True, False])
def test_image_handler_is_released_before_each_pool_drains(tmp_path, succeeds):
    refs = []
    drains = []

    class Handler:
        @classmethod
        def alloc(cls):
            return cls()

        def initWithURL_orientation_options_(self, url, orientation, options):
            refs.append(weakref.ref(self))
            return self

        def performRequests_error_(self, requests, error):
            return succeeds, None

    @contextmanager
    def pool():
        try:
            yield
        finally:
            drains.append(bool(refs) and refs[-1]() is None)

    vision = MagicMock(VNImageRequestHandler=Handler)
    observation = MagicMock()
    observation.overallScore.return_value = 0.25
    observation.data.return_value = apple.FEATURE_PRINT.pack(*([1.0] * 768))
    for kind in (
        vision.VNCalculateImageAestheticsScoresRequest,
        vision.VNGenerateImageFeaturePrintRequest,
    ):
        kind.alloc().init().results.return_value = [observation]
    modules = {
        "objc": SimpleNamespace(autorelease_pool=pool, error=RuntimeError),
        "Vision": vision,
        "Foundation": MagicMock(),
    }
    photo = tmp_path / "original.jpg"
    Image.new("RGB", (10, 10)).save(photo)
    with (
        patch.dict(sys.modules, modules),
        patch.object(apple, "available", return_value=True),
    ):
        for request in (apple.assess, apple.scene):
            if succeeds:
                request(photo)
            else:
                with pytest.raises(InvalidReview):
                    request(photo)
    assert len(refs) == 2
    assert drains == [True, True]


@pytest.mark.skipif(not apple.available(), reason="Requires native Vision on macOS 15+")
@pytest.mark.parametrize("fmt", ["JPEG", "HEIF"])
def test_native_orientation_honors_rotation_even_after_pillow_resets_exif(
    tmp_path, fmt
):
    import pillow_heif

    pillow_heif.register_heif_opener()
    photo = tmp_path / f"rotated.{fmt.lower()}"
    exif = Image.Exif()
    exif[274] = 6
    image = Image.effect_mandelbrot((112, 80), (-2, -1, 1, 1), 100).convert("RGB")
    image.save(photo, format=fmt, exif=exif.tobytes())
    if fmt == "HEIF":
        with Image.open(photo) as normalized:
            assert normalized.getexif().get(274) == 1
    assert apple._orientation(photo) == 6
    assert 0 <= apple.assess(photo).score <= 1
    result = apple.scene(photo)
    assert result.second is None and len(result.vector()) == 768
    assert apple.Scene.model_validate(result.model_dump(mode="json")) == result


def test_independent_cache_keys_and_comparable_inputs(tmp_path):
    for number in range(1, 5):
        Image.new("RGB", (20, 20), (10, 0, number)).save(tmp_path / f"{number}.png")
    photos = discover_images(tmp_path)
    database = cache.Cache(tmp_path / "test.db")
    ids = [p.image_id for p in photos]

    def native(path):
        return apple.VisionRating(score=int(path.stem) / 5, utility=False)

    def alternative(path):
        if path.stem == "1":
            raise InvalidReview("one skipped")
        return curator.Assessment(score=1 - int(path.stem) / 5, embedding="A" * 4096)

    with (
        patch.object(apple, "assess", side_effect=native) as vision,
        patch.object(curator.Curator, "assess", side_effect=alternative) as model,
    ):
        scores, hits = keeper_ratings(photos, database, mode="apple")
        assert list(scores.values()) == [20, 40, 60, 80] and not hits
        assert vision.call_count == 4 and model.call_count == 0
        scores, hits = keeper_ratings(photos, database, mode="apple-curator")
        assert scores == dict(zip(ids[1:], [25, 50, 75])) and not hits
        assert vision.call_count == 4 and model.call_count == 4
        scores, hits = keeper_ratings(photos[1:], database, mode="apple-curator")
        assert hits == 3 and list(scores.values()) == [25, 50, 75]
        with patch.object(apple, "revision", return_value="new-system-model"):
            _, hits = keeper_ratings(photos[1:], database, mode="apple-curator")
            assert hits == 0 and vision.call_count == 7 and model.call_count == 4


def test_cli_native_and_blend_have_no_network_dependency(tmp_path, monkeypatch):
    folder = tmp_path / "photos"
    folder.mkdir()
    for number in range(1, 5):
        Image.new("RGB", (20, 20), (number, 0, 0)).save(folder / f"{number}.png")
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "test.db")
    runner = CliRunner()
    with (
        patch.object(httpx.Client, "send", side_effect=AssertionError),
        patch.object(
            apple,
            "assess",
            side_effect=lambda p: apple.VisionRating(
                score=int(p.stem) / 4, utility=False
            ),
        ),
        patch.object(
            curator.Curator,
            "assess",
            return_value=curator.Assessment(score=0.5, embedding="A" * 4096),
        ),
    ):
        for mode in ("apple", "apple-curator"):
            dest = tmp_path / mode
            args = [
                "triage",
                "-i",
                str(folder),
                "-o",
                str(dest),
                "--top",
                "30%",
                "--backend",
                mode,
            ]
            result = runner.invoke(app, args)
            assert result.exit_code == 0, result.output
            assert "API calls: 0" in result.output
            assert [p.resolve() for p in dest.iterdir()] == [folder / "4.png"]
            assert runner.invoke(app, args + ["-c", "portfolio"]).exit_code == 2
