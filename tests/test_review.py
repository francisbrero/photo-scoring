"""Exercise the actual CLI and cache without network traffic or user data."""

import csv
import json
from pathlib import Path
from random import Random
from unittest.mock import patch

import httpx
import pytest
from PIL import Image, ImageFilter
from typer.testing import CliRunner

import serve_viewer
from photo_score.cli import app
from photo_score.config import ScoringConfig, get_default_config, load_config
from photo_score.inference.client import OpenRouterClient, OpenRouterError
from photo_score.inference.image_utils import load_and_preprocess_image
from photo_score.inference.quick import QuickClient, measure
from photo_score.models import DEFAULT_VISION_MODEL
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage import cache
from photo_score.storage.models import NormalizedAttributes

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    images = tmp_path / "input"
    images.mkdir()
    Image.new("RGB", (240, 160), "black").save(images / "blank.png")
    return images


def test_defaults_and_invalid_config():
    assert load_config(ROOT / "configs/default.yaml") == get_default_config()
    assert load_config(ROOT / "configs/quick.yaml").model.name == QuickClient.model_name
    with pytest.raises(ValueError, match="positive"):
        ScoringConfig(
            weights={"technical": dict(sharpness=0, exposure_balance=0, noise_level=0)}
        )


def test_quick_detail_and_exposure():
    with Image.open(ROOT / "packages/webapp/public/samples/1.webp") as image:
        sharp = measure(image)
        blurred = measure(image.filter(ImageFilter.GaussianBlur(12)))
    assert sharp["sharpness"] > blurred["sharpness"]
    assert (
        sharp["exposure_balance"]
        > measure(Image.new("L", (32, 32), 255))["exposure_balance"]
    )
    assert all(0 <= n <= 1 for n in sharp.values())


@pytest.mark.parametrize("filename", [f"{i}.webp" for i in range(1, 11)])
def test_quick_prefers_original_over_blur_and_noise(filename):
    reducer = ScoringReducer(get_default_config())

    def score(image: Image.Image) -> float:
        attrs = NormalizedAttributes(image_id="sample", **measure(image))
        return reducer.compute_scores("sample", filename, attrs).final_score

    path = ROOT / "packages/webapp/public/samples" / filename
    with load_and_preprocess_image(path, 512) as original:
        noise = Image.frombytes(
            "L", original.size, Random(42).randbytes(original.width * original.height)
        )
        blurred = original.filter(ImageFilter.GaussianBlur(5))
        noisy = Image.blend(original, noise.convert("RGB"), 0.2)
        assert score(original) > max(score(blurred), score(noisy))


def test_quick_does_not_confuse_grain_with_detail():
    noise = Image.frombytes("L", (512, 320), Random(42).randbytes(512 * 320))
    attrs = measure(noise)
    assert attrs["sharpness"] < 0.12
    assert attrs["noise_level"] < 0.3
    assert attrs["composition"] < 0.25
    blank = measure(Image.new("RGB", (1, 1), "white"))
    assert blank["sharpness"] == blank["exposure_balance"] == 0


@pytest.mark.parametrize("mode", ["RGBA", "P"])
def test_transparent_pixels_are_rendered_on_white(tmp_path, mode):
    path = tmp_path / "transparent.png"
    hidden = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    hidden.convert(mode).save(path)
    with load_and_preprocess_image(path) as preview:
        assert preview.getpixel((0, 0)) == (255, 255, 255)


def test_quick_run_and_rescore_without_inference(folder, tmp_path, monkeypatch):
    (folder / "bad.png").write_bytes(b"bad")
    nested = folder / "nested"
    nested.mkdir()
    Image.new("RGB", (65, 92), "gray").save(nested / "other.webp")
    first = tmp_path / "first.csv"
    second = tmp_path / "second.csv"
    args = ["-i", str(folder), "-c", str(ROOT / "configs/quick.yaml")]
    runner = CliRunner()
    with patch.object(httpx.Client, "post", side_effect=AssertionError):
        run = runner.invoke(app, ["run", *args, "-o", str(first)])
        assert run.exit_code == 0, run.output
        assert "Processed: 2 images" in run.output
    with patch.object(QuickClient, "analyze_image", side_effect=AssertionError):
        result = runner.invoke(app, ["rescore", *args, "-o", str(second)])
        assert result.exit_code == 0, result.output
    assert first.read_bytes() == second.read_bytes()
    monkeypatch.setattr(serve_viewer, "PHOTOS_DIR", folder)
    monkeypatch.setattr(serve_viewer, "CSV_FILE", first)
    library = serve_viewer.build_library()
    assert library["skipped"] == 0
    assert {p["name"] for p in library["photos"]} == {"blank.png", "nested/other.webp"}
    assert library["photos"][0]["attributes"]["exposure_balance"] == 0
    with pytest.raises(ValueError):
        serve_viewer._photo_path("../outside.jpg")


def test_cloud_review_deduplication_and_revision(folder, tmp_path, monkeypatch):
    (folder / "duplicate.png").write_bytes((folder / "blank.png").read_bytes())
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    result = {
        "composition": 0.8,
        "subject_strength": 0.9,
        "visual_appeal": 0.7,
        "sharpness": 0.8,
        "exposure_balance": 0.75,
        "noise_level": 0.9,
        "description": "A test frame.",
        "critique": "Deep shadows.",
        "tip": "Lift the blacks.",
    }
    reply = httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(result)}}]}
    )
    runner = CliRunner()
    config = tmp_path / "score.yaml"
    output = tmp_path / "scores.csv"
    args = [
        "run",
        "-i",
        str(folder),
        "-o",
        str(output),
        "--overwrite",
        "--backend",
        "cloud",
    ]
    with patch.object(httpx.Client, "post", return_value=reply) as post:
        run = runner.invoke(app, args)
        assert run.exit_code == 0, run.output
        post.assert_called_once()
        assert post.call_args.kwargs["json"]["model"] == DEFAULT_VISION_MODEL
        with output.open() as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == 2 and rows[0]["description"] == "A test frame."
        assert {row["critique"] for row in rows} == {"Deep shadows."}
        assert {row["tip"] for row in rows} == {"Lift the blacks."}
        # A partial cache should be enough to recover the caption offline.
        with patch.object(cache.Cache, "get_metadata", return_value=None):
            recovered = runner.invoke(app, args)
            assert recovered.exit_code == 0, recovered.output
            with output.open() as stream:
                assert list(csv.DictReader(stream)) == rows
            post.assert_called_once()
        config.write_text("category_weights: {aesthetic: 0.1, technical: 0.9}")
        assert runner.invoke(app, [*args, "-c", str(config)]).exit_code == 0
        post.assert_called_once()
        config.write_text("model: {version: next-revision}")
        assert runner.invoke(app, [*args, "-c", str(config)]).exit_code == 0
        assert post.call_count == 2

        # No client is needed to rescore a previous cloud review.
        monkeypatch.delenv("OPENROUTER_API_KEY")
        rescore = runner.invoke(
            app,
            ["rescore", *args[1:-2], "-c", str(ROOT / "configs/default.yaml")],
        )
        assert rescore.exit_code == 0, rescore.output
        with output.open() as stream:
            assert list(csv.DictReader(stream)) == rows
        assert post.call_count == 2


@pytest.mark.parametrize(
    "reply", [{}, {"choices": []}, {"choices": [{"message": {"content": "{}"}}]}]
)
def test_bad_provider_reply_is_not_a_score(folder, reply):
    with OpenRouterClient(api_key="test") as client:
        with patch.object(
            client.client, "post", return_value=httpx.Response(200, json=reply)
        ):
            with pytest.raises(OpenRouterError):
                client.analyze_image("id", folder / "blank.png", client.model_version)


def test_all_failures_exit_nonzero(folder, tmp_path):
    output = tmp_path / "out.csv"
    (folder / "blank.png").write_bytes(b"unreadable")
    run = CliRunner().invoke(
        app, ["run", "-i", str(folder), "-o", str(output), "-b", "quick"]
    )
    assert run.exit_code == 1
    assert "No images were scored" in run.output
    assert not output.exists()


def test_provider_failure_stops_a_batch_and_keeps_completed_reviews(
    folder, tmp_path, monkeypatch
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "unused")
    for color in ("red", "white"):
        Image.new("RGB", (240, 160), color).save(folder / f"{color}.png")
    output = tmp_path / "partial.csv"
    review = {
        **measure(Image.new("RGB", (240, 160), "black")),
        "description": "Black frame.",
        "critique": "No visible subject.",
        "tip": "Check the lens cap.",
    }
    valid = httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(review)}}]}
    )
    args = ["run", "-i", str(folder), "-o", str(output), "--backend", "cloud"]
    with patch.object(
        httpx.Client, "post", side_effect=[valid, httpx.Response(402)]
    ) as post:
        result = CliRunner().invoke(app, args)
        assert result.exit_code == 1
        assert "Batch stopped" in result.output and "402" in result.output
        assert post.call_count == 2
    with output.open() as stream:
        assert [row["image_path"] for row in csv.DictReader(stream)] == ["blank.png"]
    with patch.object(httpx.Client, "post", return_value=valid) as post:
        result = CliRunner().invoke(app, [*args, "--overwrite"])
        assert result.exit_code == 0 and post.call_count == 2
    with output.open() as stream:
        assert len(list(csv.DictReader(stream))) == 3


@pytest.mark.parametrize(
    "change", [{"tip": "  "}, {"sharpness": True}, {"critique": None}]
)
def test_malformed_feedback_and_boolean_ratings_are_rejected(folder, change):
    response = {
        **measure(Image.new("RGB", (240, 160), "black")),
        "description": "Black frame.",
        "critique": "No visible subject.",
        "tip": "Check the lens cap.",
        **change,
    }
    with OpenRouterClient(api_key="test") as client:
        with patch.object(client, "call_api", return_value=response):
            with pytest.raises(OpenRouterError):
                client.analyze_photo("id", folder / "blank.png", client.model_version)


def test_default_and_weights_only_config_stay_offline(folder, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "unused")
    config = tmp_path / "weights.yaml"
    config.write_text("category_weights: {aesthetic: 0.1, technical: 0.9}")
    runner = CliRunner()
    args = ["-i", str(folder), "-o", str(tmp_path / "scores.csv"), "--overwrite"]
    with patch.object(httpx.Client, "post", side_effect=AssertionError) as post:
        result = runner.invoke(app, ["run", *args])
        assert result.exit_code == 0 and "local/pillow" in result.output
        for command in ["rescore", "run"]:
            result = runner.invoke(app, [command, *args, "-c", str(config)])
            assert result.exit_code == 0, result.output
        post.assert_not_called()


def test_bad_options_preserve_originals(folder, tmp_path):
    runner = CliRunner()
    image = folder / "blank.png"
    original = image.read_bytes()
    result = runner.invoke(
        app, ["run", "-i", str(folder), "-o", str(image), "--overwrite"]
    )
    assert result.exit_code == 1
    assert image.read_bytes() == original
    config = tmp_path / "oops.yaml"
    config.write_text("not: [valid")
    output = tmp_path / "scores.csv"
    for cmd in ("run", "rescore"):
        result = runner.invoke(
            app, [cmd, "-i", str(folder), "-o", str(output), "-c", str(config)]
        )
        assert result.exit_code == 1 and "Invalid scoring config" in result.output
    assert not output.exists()


@pytest.mark.parametrize("valid", [True, False])
def test_comparison_uses_both_judges(folder, tmp_path, monkeypatch, valid):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture")
    output = tmp_path / "calibration.csv"
    aes = {"composition": 0.7, "subject_strength": 0.5, "visual_appeal": 0.9}
    tech = {"sharpness": 0.8, "exposure": 0.7, "noise_level": 0.6}
    replies = [
        {"scene_type": "portrait"},
        aes,
        {**aes, "composition": 0.9},
        tech if valid else {},
        tech if valid else {"sharpness": 2},
        {"description": "Portrait"},
        {
            "summary": "Natural pose.",
            "working_well": ["Framing."],
            "could_improve": ["Crop."],
            "key_recommendation": "Move closer.",
        },
    ]
    with patch.object(OpenRouterClient, "call_api", side_effect=replies) as calls:
        result = CliRunner().invoke(
            app, ["calibrate", "-i", str(folder), "-o", str(output)]
        )
    if not valid:
        assert result.exit_code == 1 and not output.exists()
        return
    assert result.exit_code == 0, result.output
    assert calls.call_count == 7
    with output.open() as stream:
        row = next(csv.DictReader(stream))
    assert row["image_path"] == "blank.png"
    assert row["qwen_aesthetic"] == "0.70/0.50/0.90"
    assert row["gemini_aesthetic"] == "0.90/0.50/0.90"
    assert row["composition"] == "0.8"
    assert "Move closer." in row["improvements"]


def test_nested_exif_capture_details_and_gps(folder):
    from datetime import datetime

    from PIL import ExifTags
    from PIL.TiffImagePlugin import IFDRational

    from photo_score.ingestion.metadata import extract_exif

    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "Example"
    exif[ExifTags.IFD.Exif] = {
        ExifTags.Base.DateTimeOriginal: "2026:03:12 11:15:12",
        ExifTags.Base.LensModel: "35 mm",
    }
    exif[ExifTags.IFD.GPSInfo] = {
        1: "N",
        2: tuple(map(IFDRational, (48, 30, 0))),
        3: "W",
        4: tuple(map(IFDRational, (2, 15, 0))),
    }
    image = folder / "test.jpg"
    Image.new("RGB", (80, 60)).save(image, exif=exif)
    assert extract_exif(image) == {
        "timestamp": datetime(2026, 3, 12, 11, 15, 12),
        "latitude": 48.5,
        "longitude": -2.25,
        "camera_make": "Example",
        "lens_model": "35 mm",
    }


def test_safe_file_names_and_invalid_rows(folder, tmp_path, monkeypatch):
    (folder / "blank.png").rename(folder / "=test, 'frame'.png")
    output = tmp_path / "out.csv"
    run = CliRunner().invoke(app, ["run", "-i", str(folder), "-o", str(output)])
    assert run.exit_code == 0, run.output
    with output.open() as stream:
        assert next(csv.DictReader(stream))["image_path"] == "'=test, 'frame'.png"
    with output.open("a") as stream:
        stream.write("missing.png,32,0.2,0.5,broken\n")
    monkeypatch.setattr(serve_viewer, "PHOTOS_DIR", folder)
    monkeypatch.setattr(serve_viewer, "CSV_FILE", output)
    library = serve_viewer.build_library()
    assert library["skipped"] == 1
    assert library["photos"][0]["name"] == "=test, 'frame'.png"
    assert library["photos"][0]["source"] == "local/pillow"


def test_local_download_must_contain_weights_and_processor(tmp_path):
    from photo_score.inference.local.model_manager import ModelManager

    manager = ModelManager(tmp_path)
    path = tmp_path / manager.model_id.replace("/", "--")
    path.mkdir()
    for name in ("config", "preprocessor_config", "tokenizer", "tokenizer_config"):
        (path / f"{name}.json").write_text("{}")
    assert not manager.is_model_available()
    assert manager.list_models() == []
    (path / "model.safetensors.index.json").write_text(
        json.dumps({"weight_map": {"a": "one.safetensors", "b": "two.safetensors"}})
    )
    (path / "one.safetensors").write_bytes(b"weights")
    assert manager.get_model_path() is None
    (path / "two.safetensors").write_bytes(b"weights")
    assert manager.get_model_path() is None
    (path / "chat_template.json").write_text('{"chat_template":"test"}')
    assert manager.get_model_path() == path
    (path / "one.safetensors").write_bytes(b"")
    assert manager.get_model_path() is None
    (path / "one.safetensors").write_bytes(b"weights")
    assert manager.list_models()[0].model_id == manager.model_id


def test_local_qwen_one_review_on_cache_miss_only(folder, tmp_path):
    from photo_score.inference.local.qwen_client import QwenLocalClient

    frame = Image.new("RGB", (240, 160), "black")
    frame.paste("white", (60, 30, 180, 125))
    frame.save(folder / "blank.png")
    client = QwenLocalClient(tmp_path, device="cpu")
    config = ROOT / "configs/local.yaml"
    assert client.model_name == load_config(config).model.name
    assert client.model_version == load_config(config).model.version
    review = dict(
        composition=80,
        subject_strength=70,
        visual_appeal=70,
        sharpness=0.6,
        exposure_balance=0.8,
        noise_level=0.7,
        description="A mountain.",
        location_country="Guess",
        critique="Clouds frame the peak.",
        tip="Keep the sky.",
    )
    runner = CliRunner()
    args = [
        "-i",
        str(folder),
        "-c",
        str(config),
        "-o",
        str(tmp_path / "out.csv"),
        "--overwrite",
    ]
    with (
        patch(
            "photo_score.inference.factory._create_local_client", return_value=client
        ),
        patch.object(
            client, "_run_inference", return_value=json.dumps(review)
        ) as generate,
        patch.object(httpx.Client, "post", side_effect=AssertionError),
    ):
        for command in ["run", "run", "rescore"]:
            result = runner.invoke(app, [command, *args])
            assert result.exit_code == 0, result.output
        generate.assert_called_once()
    with (tmp_path / "out.csv").open() as stream:
        row = next(csv.DictReader(stream))
    attributes = json.loads(row["attributes"])
    expected = measure(frame)
    for field in ("composition", "subject_strength", "visual_appeal"):
        assert attributes[field] == (review[field] / 100 + expected[field]) / 2
    for field in ("sharpness", "exposure_balance", "noise_level"):
        assert attributes[field] == expected[field]
    assert row["location_country"] == ""
    assert row["tip"] == review["tip"]


def test_local_qwen_skips_uniform_frames(folder, tmp_path):
    from photo_score.inference.local.qwen_client import QwenLocalClient

    client = QwenLocalClient(tmp_path, device="cpu")
    with patch.object(client, "_run_inference", side_effect=AssertionError):
        attrs, response = client.analyze_photo(
            "blank", folder / "blank.png", client.model_version
        )
    assert attrs.exposure_balance == attrs.sharpness == 0
    assert "skipped" in response.critique


def test_local_qwen_skips_static(folder, tmp_path):
    from photo_score.inference.local.qwen_client import QwenLocalClient

    path = folder / "noise.png"
    Image.frombytes("L", (640, 480), Random(42).randbytes(640 * 480)).save(path)
    client = QwenLocalClient(tmp_path, device="cpu")
    with patch.object(client, "_run_inference", side_effect=AssertionError):
        attrs, response = client.analyze_photo("noise", path, client.model_version)
    assert attrs.sharpness < 0.1
    assert "skipped" in response.critique
