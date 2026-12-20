"""Exercise offline triage and the benchmark without weights or network access."""

import hashlib
import json
from collections import Counter
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
from PIL import Image
from typer.testing import CliRunner

from evals.triage.compare import paired_interval
from evals.triage.curator import compare_saved
from evals.triage.dataset import HERE, manifest, references, split_for, variant
from evals.triage.metrics import compare, ranks, read_scores, summarize
from evals.triage.report import build
from evals.triage.unblended import recover
from photo_score.cli import app
from photo_score.inference.errors import InvalidReview, LocalInferenceError
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.storage.models import NormalizedAttributes
from photo_score.triage.local import (
    CRITERIA,
    photo_scores,
    rating,
    shortlist,
    unique_photos,
)


def test_rank_metrics_and_ties():
    assert ranks([4, 1, 1, 4, 2]) == [4.5, 1.5, 1.5, 4.5, 3]
    reference = {"a": 90, "b": 70, "c": 50}
    perfect = compare(reference, reference, ["a", "b"])
    assert perfect["spearman"] == 1
    assert perfect["pairs_pct"] == 100
    assert perfect["mae"] == 0
    assert perfect["overlap"] == 2
    assert perfect["ideal_mean"] == perfect["selected_mean"] == 80
    reverse = compare(reference, {"c": 90, "b": 70, "a": 50}, ["c"])
    assert reverse["spearman"] == -1
    assert reverse["pairs_pct"] == reverse["overlap"] == 0
    assert reverse["mae"] == 26.67
    tied = compare(reference, dict.fromkeys(reference, 70), ["a"])
    assert tied["spearman"] is None
    assert tied["pairs_pct"] == 50
    # Ignore the reference tie, give the scorer's tie half credit.
    partly_tied = compare({"b": 1, "a": 1, "c": 0}, {"a": 0, "b": 1, "c": 0}, ["b"])
    assert partly_tied["pairs_pct"] == 75
    assert partly_tied["ideal"] == ["a"]
    with pytest.raises(ValueError):
        compare(reference, {"a": 10}, ["a"])
    with pytest.raises(ValueError):
        compare(reference, reference, ["a", "a"])


def test_reference_is_frozen_and_covers_all_inputs():
    assert hashlib.sha256((HERE / "reference.tsv").read_bytes()).hexdigest() == (
        "48baf99f817c20c10a99243ccc4beb7853fcbf3cf5780f1b13c289332ed93991"
    )
    inputs = manifest()
    labels = references()
    assert len(inputs) == len(set(inputs.values())) == 124
    assert set(labels) == {Path(name).name for name in inputs}
    assert Counter(map(split_for, labels)) == {"dev": 40, "holdout": 60, "stress": 24}
    assert all(
        row["note"] and all(0 <= float(row[k]) <= 100 for k in CRITERIA)
        for row in labels.values()
    )
    assert Counter(
        variant(n).split("-")[0] for n in labels if split_for(n) == "stress"
    ) == {"blur": 6, "noise": 6, "dark": 6, "clipped": 6}


def test_paired_resampling_preserves_photo_identity():
    values = [10, 20, 40, 50, 90, 90]
    assert paired_interval(values, values, values, repeats=100) == (0, 0)
    inverse = [100 - v for v in values]
    assert paired_interval(values, inverse, values, repeats=100) == (2, 2)


def test_saved_ratings_reproduce_the_same_picks():
    for path in (HERE / "results").glob("*.tsv"):
        split = path.stem.rsplit("-", 1)[1]
        if path.name.startswith("curator-v1-"):
            result = compare_saved(path.parent, split)
            assert (
                len(result["picks"]) == {"dev": 40, "holdout": 60, "stress": 24}[split]
            )
            if split == "stress":
                assert sum(result["original_wins"].values()) == 24
            continue
        ratings = read_scores(path)
        summary = summarize(ratings, split, 20)
        assert summary["k"] == summary["count"] // 5
        for key in CRITERIA:
            assert len(summary[key]["picks"]) == summary["k"]
            if split == "stress":
                assert len(summary[key]["original_wins"]) == 4
        with pytest.raises(ValueError, match="shortlist"):
            summarize(ratings, split, 20, {key: [] for key in CRITERIA})
        with pytest.raises(ValueError, match="exactly once"):
            summarize(dict(list(ratings.items())[1:]), split, 20)


def test_offline_report_reproduces_recorded_holdout_without_images(tmp_path):
    dest = tmp_path / "offline.html"
    build(dest)
    html = dest.read_text()
    assert "EVALUATION_DATA" not in html and "data:image/jpeg" not in html
    data, _ = json.JSONDecoder().raw_decode(html.split("const data = ", 1)[1])
    assert set(data) == {"dev", "holdout", "stress"}
    assert len(data["stress"]["variants"]) == 24
    stats = data["holdout"]["stats"]
    assert stats["local"]["k"] == 12
    assert stats["local"]["quality"] == stats["quick"]["quality"]
    assert (
        stats["quick"]["portfolio"]["overlap"]
        == stats["local"]["portfolio"]["overlap"]
        == 5
    )
    assert stats["unblended"]["standout"]["overlap"] == 5
    assert stats["local"]["standout"]["overlap"] == 4
    assert stats["quick"]["standout"]["overlap"] == 3


@pytest.mark.parametrize("value", ["nan", "inf", "101", "-1", "5\nx\t4\t3\t5"])
def test_eval_rejects_bad_ratings_and_duplicates(tmp_path, value):
    path = tmp_path / "ratings.tsv"
    path.write_text(f"file\tstandout\tquality\tportfolio\nx\t4\t3\t{value}\n")
    with pytest.raises(ValueError):
        read_scores(path)


def _review(value):
    return json.dumps(
        {
            "description": "A framed landscape.",
            "composition": round(100 * value),
            "subject_strength": round(100 * value),
            "visual_appeal": round(100 * value),
            "critique": "The midtones stand out against the sky.",
            "tip": "Trim the sky.",
        }
    )


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setenv("OPENROUTER_API_KEY", "never-used")
    folder = tmp_path / "photos"
    folder.mkdir()
    (folder / "0.png").write_bytes(b"damaged")
    for number in range(1, 4):
        source = (
            Path(__file__).parents[1] / f"packages/webapp/public/samples/{number}.webp"
        )
        (folder / source.name).write_bytes(source.read_bytes())
    (folder / "copy.webp").write_bytes((folder / "1.webp").read_bytes())
    return folder


def test_local_triage_uses_one_review_per_content_and_skips_a_bad_first_photo(
    folder, tmp_path
):
    runner = CliRunner()
    client = QwenLocalClient(tmp_path, device="cpu")
    args = ["triage", "-i", str(folder), "-o", str(tmp_path / "picks"), "--top", "25%"]
    with (
        patch(
            "photo_score.inference.factory._create_local_client", return_value=client
        ),
        patch.object(
            client,
            "_run_inference",
            side_effect=[_review(0.5), _review(0.91), _review(0.6)],
        ) as model,
        patch.object(httpx.Client, "post", side_effect=AssertionError),
    ):
        for index, key in enumerate(CRITERIA):
            result = runner.invoke(
                app, [*args, "--backend", "local", "--criteria", key, "--overwrite"]
            )
            assert result.exit_code == 0, result.output
            assert "Found 4 images." in result.output
            assert "Scored: 3" in result.output
            assert f"Cached reviews: {3 if index else 0}" in result.output
            files = list((tmp_path / "picks").iterdir())
            assert len(files) == 1 and files[0].is_symlink()
            if key == "standout":
                assert files[0].resolve() == (folder / "2.webp").resolve()
        assert model.call_count == 3
        quick = runner.invoke(app, [*args, "--overwrite"])
        assert quick.exit_code == 0 and "Backend: quick" in quick.output
        assert "Cached reviews: 0" in quick.output
        assert (
            runner.invoke(app, [*args, "--criteria", "dramatic skies"]).exit_code != 0
        )


@pytest.mark.parametrize(
    "backend,model", [("quick", QuickClient), ("local", QwenLocalClient)]
)
def test_cli_can_match_the_weighted_library_from_cache(
    tmp_path, monkeypatch, backend, model
):
    folder = tmp_path / "source"
    folder.mkdir()
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "test.db")
    db = cache.Cache()
    for i in range(2):
        Image.new("RGB", (20, 20), (i, 0, 0)).save(folder / f"{i}.png")
    for photo in discover_images(folder):
        visual, technical = (0.9, 0.3) if photo.filename == "0.png" else (0.4, 0.9)
        db.store_attributes(
            NormalizedAttributes(
                image_id=photo.image_id,
                model_name=model.model_name,
                model_version=model.model_version,
                composition=visual,
                subject_strength=visual,
                visual_appeal=visual,
                sharpness=technical,
                exposure_balance=technical,
                noise_level=technical,
            )
        )
    runner = CliRunner()
    dest = tmp_path / "out"
    args = [
        "triage",
        "-i",
        str(folder),
        "-o",
        str(dest),
        "--top",
        "1",
        "--backend",
        backend,
        "--overwrite",
        "--aesthetic-weight",
    ]
    with patch.object(httpx.Client, "send", side_effect=AssertionError):
        for weight, winner in [(0, "1.png"), (60, "0.png"), (100, "0.png")]:
            result = runner.invoke(app, [*args, str(weight)])
            assert result.exit_code == 0, result.output
            assert "Cached reviews: 2" in result.output
            assert [p.resolve().name for p in dest.iterdir()] == [winner]
        if backend == "local":
            with patch(
                "photo_score.inference.factory._create_local_client",
                side_effect=AssertionError,
            ):
                result = runner.invoke(app, [*args, "0", "--saved-only"])
                assert result.exit_code == 0, result.output
                assert [p.resolve().name for p in dest.iterdir()] == ["1.png"]
                Image.new("RGB", (20, 20), (67, 45, 99)).save(folder / "new.png")
                result = runner.invoke(app, [*args, "0", "--saved-only"])
                assert result.exit_code == 1
                assert "saved reviews are missing" in result.output
                assert [p.resolve().name for p in dest.iterdir()] == ["1.png"]
        assert runner.invoke(app, [*args, "101"]).exit_code == 2
        assert runner.invoke(app, [*args, "0", "-c", "quality"]).exit_code == 2


def test_local_quality_matches_quick_and_errors_are_distinct(tmp_path):
    path = tmp_path / "large.png"
    Image.linear_gradient("L").resize((1791, 1033)).save(path)
    client = QwenLocalClient(tmp_path, device="cpu")
    quick = QuickClient().analyze_image("hash", path, QuickClient.model_version)
    with patch.object(client, "_run_inference", return_value=_review(0.8)):
        review = client.review(path)
    for field in ("sharpness", "exposure_balance", "noise_level"):
        assert getattr(quick, field) == getattr(review, field)
    local = review.attributes("hash", client.model_name, client.model_version)
    raw = recover(quick, local)
    assert raw.composition == raw.subject_strength == raw.visual_appeal == 0.8
    with pytest.raises(ValueError, match="original"):
        recover(quick, local.model_copy(update={"composition": 0.234567}))
    with pytest.raises(ValueError, match="paired"):
        recover(quick, local.model_copy(update={"image_id": "other"}))
    with pytest.raises(ValueError, match="Technical"):
        recover(quick, local.model_copy(update={"sharpness": 1.0}))
    with (
        patch.object(client, "_run_inference", return_value="not JSON"),
        pytest.raises(InvalidReview),
    ):
        client.review(path)
    with (
        patch.object(client, "_run_inference", side_effect=OSError("model missing")),
        pytest.raises(LocalInferenceError) as err,
    ):
        client.review(path)
    assert not isinstance(err.value, InvalidReview)


@pytest.mark.parametrize("device", ["mps", "cpu", "cuda"])
def test_qwen_releases_unused_metal_buffers_without_changing_token_scores(
    tmp_path, device
):
    photo = tmp_path / "gradient.png"
    Image.linear_gradient("L").save(photo)
    mps = MagicMock()
    torch = SimpleNamespace(inference_mode=nullcontext, mps=mps)
    client = QwenLocalClient(tmp_path, device)
    client._model = MagicMock()
    client._processor = MagicMock()
    client._processor.apply_chat_template.return_value.to.return_value = {
        "input_ids": SimpleNamespace(shape=(1, 4))
    }
    client._processor.batch_decode.side_effect = [[_review(0.8)], ["not JSON"]]

    def generate(**options):
        processors = options["logits_processor"]
        if device == "mps":
            (processor,) = processors
            scores = object()
            for step in range(33):
                assert processor(None, scores) is scores
                assert mps.empty_cache.call_count == 1 + step // 4
        else:
            assert processors is None
        return MagicMock()

    client._model.generate.side_effect = generate
    with patch.dict("sys.modules", torch=torch):
        client.review(photo)
        assert mps.empty_cache.call_count == (10 if device == "mps" else 0)
        mps.reset_mock()
        with pytest.raises(InvalidReview):
            client.review(photo)
        assert mps.empty_cache.call_count == (10 if device == "mps" else 0)


def test_stop_after_photo_and_stable_ties(folder):
    from photo_score.config import get_default_config
    from photo_score.scoring.pipeline import ScoringPipeline

    records = unique_photos(discover_images(folder))
    assert len(records) == 4
    pipeline = ScoringPipeline(get_default_config(), cache.Cache(), QuickClient())
    progress = []
    results = photo_scores(
        records,
        pipeline,
        progress=lambda i, n: progress.append((i, n)),
        cancelled=lambda: len(progress) == 3,
    )
    assert len(results) == 2 and progress == [(0, 4), (1, 4), (2, 4)]
    results[1].aesthetic_score = results[0].aesthetic_score
    assert shortlist(results, "standout", 1) == results[:1]
    with pytest.raises(ValueError):
        rating(results[0], "unknown")
    with pytest.raises(ValueError):
        shortlist(results, "quality", 0)
