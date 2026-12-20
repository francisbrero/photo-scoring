"""A shortlist should cover different moments without losing any candidates."""

from base64 import b64encode
from math import nan, sqrt
from unittest.mock import patch

import httpx
import numpy as np
import pytest
from PIL import Image
from typer.testing import CliRunner

from evals.shoots.highlights import count_edit
from photo_score.cli import app
from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.inference.local import apple, curator, qwen_vision, siglip
from photo_score.ingestion.discover import discover_images
from photo_score.storage import cache
from photo_score.triage.comparison import comparison_methods, saved_scores
from photo_score.triage.editor import _inclusion, editor_priorities, siglip_priorities
from photo_score.triage.highlights import highlight_priorities
from photo_score.triage.selection import keeper_ratings, rank_photos


def scene(axis, *, second=None, people=0, similar=0):
    vector = [0.0] * 768
    vector[0] = similar
    vector[axis] = sqrt(1 - similar**2)
    return apple.Scene(
        embedding=b64encode(apple.FEATURE_PRINT.pack(*vector)),
        people=people,
        second=second,
    )


def test_adjacent_variants_are_deferred_and_can_still_be_reviewed():
    ratings = {"a": 91, "b": 90, "c": 89, "d": 88, "e": 85, "f": 82}
    scenes = {
        "a": scene(0, second=0),
        "b": scene(1, second=5, similar=0.97),
        "c": scene(2, second=700),
        "d": scene(2, second=713),
        "e": scene(3, second=1500),
        "f": scene(4, second=2400),
    }
    alternatives = {}
    priorities = highlight_priorities(ratings, scenes, alternatives=alternatives)
    assert alternatives == {"b": "a", "d": "c"}
    order = sorted(priorities, key=priorities.get, reverse=True)
    assert order[:4] == ["a", "c", "e", "f"]
    assert sorted(order[4:]) == ["b", "d"]
    assert highlight_priorities(dict(reversed(ratings.items())), scenes) == priorities
    assert highlight_priorities(ratings, scenes, cancelled=lambda: True) == {}
    with pytest.raises(ValueError):
        highlight_priorities(ratings, {})
    assert highlight_priorities({}, {}) == {}


def test_alternatives_require_a_direct_match_and_never_change_the_order():
    ratings = {"a": 90, "b": 89, "c": 88, "d": 87, "e": 86}
    scenes = {
        "a": scene(0, second=0),
        "b": scene(1, second=13, similar=0.88),
        "c": scene(2, second=700, similar=0.95),
        "d": scene(3, similar=0.98),
        "e": scene(4, similar=0.91),
    }
    alternatives = {}
    order = highlight_priorities(ratings, scenes, alternatives=alternatives)
    assert alternatives == {"b": "a", "d": "a"}
    assert order == highlight_priorities(ratings, scenes)


def test_short_edit_spreads_scenes_then_strong_alternates_return_within_budget():
    # A and B are two different exposures of the same view. A varied first
    # five should not bury B behind dozens of lower-rated photos.
    ratings = {"a": 95, "b": 94, **{f"other-{i:02}": 85 for i in range(98)}}
    scenes = {
        "a": scene(0, second=0),
        "b": scene(0, second=5),
        **{f"other-{i:02}": scene(i + 1, second=(i + 1) * 600) for i in range(98)},
    }
    alternatives = {}
    order = list(highlight_priorities(ratings, scenes, alternatives=alternatives))
    assert order[:5] == ["a", "other-00", "other-01", "other-02", "other-03"]
    assert "b" in order[5:30]
    assert alternatives == {"b": "a"}
    assert sorted(order) == sorted(ratings)


def test_people_bonus_fades_after_opening_without_changing_raw_scores():
    ratings = {f"person-{i}": 80 for i in range(9)} | {"view": 82}
    scenes = {k: scene(i, people=float(k != "view")) for i, k in enumerate(ratings)}
    before = ratings.copy()
    order = list(highlight_priorities(ratings, scenes))
    assert order[:2] == ["person-0", "person-1"]
    assert "view" in order[2:4]
    assert ratings == before


def test_clock_is_optional_and_dates_help_when_quality_is_close():
    ratings = {"a": 90, "b": 88, "c": 85}
    undated = {k: scene(i) for i, k in enumerate(ratings)}
    assert list(highlight_priorities(ratings, undated)) == ["a", "b", "c"]
    undated["c"] = scene(2, people=0.9)
    assert list(highlight_priorities(ratings, undated)) == ["a", "c", "b"]
    dated = {
        k: scene(i, second=t) for i, (k, t) in enumerate(zip(ratings, [0, 600, 86400]))
    }
    assert list(highlight_priorities(ratings, dated)) == ["a", "c", "b"]
    assert list(
        highlight_priorities(dict.fromkeys("cba", 80), dict.fromkeys("abc", scene(1)))
    ) == list("abc")


@pytest.mark.parametrize(
    "value", [b"", b"bad", bytes(3072), apple.FEATURE_PRINT.pack(*([nan] * 768))]
)
def test_bad_feature_print_is_rejected(value):
    with pytest.raises(ValueError):
        apple.Scene(embedding=b64encode(value), people=0, second=None)


@pytest.fixture
def photos(tmp_path, monkeypatch):
    folder = tmp_path / "source"
    folder.mkdir()
    for i in range(6):
        group = folder / ("A" if i < 3 else "B")
        group.mkdir(exist_ok=True)
        Image.new("RGB", (24, 24), (i, 40, 100)).save(group / f"{i}.png")
    monkeypatch.setattr(cache, "DEFAULT_CACHE_DB", tmp_path / "cache.db")
    monkeypatch.setattr(
        apple,
        "assess",
        lambda p: apple.VisionRating(score=0.9 - int(p.stem) * 0.01, utility=False),
    )
    monkeypatch.setattr(
        curator.Curator, "assess", lambda *_: pytest.fail("Curator ran")
    )
    monkeypatch.setattr(httpx.Client, "send", lambda *_: pytest.fail("Network request"))
    return folder


def test_replay_needs_complete_features_and_recomputes_only_invalid_rows(photos):
    db = cache.Cache()
    records = discover_images(photos)
    order, hits = keeper_ratings(records, db, mode="apple")
    assert len(order) == 6 and not hits
    with (
        patch.object(apple, "assess", side_effect=AssertionError),
        patch.object(apple, "scene", side_effect=lambda p: scene(int(p.stem))) as model,
    ):
        assert list(dict(saved_scores(records, db))) == ["Apple Vision"]
        priorities, hits = keeper_ratings(records, db, mode="apple-highlights")
        assert hits == 0 and model.call_count == 6
        assert dict(saved_scores(records, db))["Travel highlights"] == priorities
        second, hits = keeper_ratings(records[::-1], db, mode="apple-highlights")
        assert hits == 6 and second == priorities
        key = records[0].image_id
        db.store_inference(
            key, apple.SCENE_MODEL, apple.revision(), {"embedding": "bad"}
        )
        assert list(dict(saved_scores(records, db))) == ["Apple Vision"]
        assert model.call_count == 6
        third, hits = keeper_ratings(records, db, mode="apple-highlights")
        assert hits == 5 and third == priorities and model.call_count == 7
    assert comparison_methods("apple-highlights", include_builtins=True) == [
        "Quick estimates"
    ]


def test_failed_feature_is_visible_as_unscored_and_can_be_retried(photos, monkeypatch):
    def first(path):
        if path.stem == "1":
            raise InvalidReview("Try again")
        return scene(int(path.stem))

    db = cache.Cache()
    records = discover_images(photos)
    monkeypatch.setattr(apple, "scene", first)
    priorities, _ = keeper_ratings(records, db, mode="apple-highlights")
    assert len(priorities) == 5
    assert len(rank_photos(records, priorities, db).ordered) == 5
    assert "Travel highlights" not in dict(saved_scores(records, db))
    monkeypatch.setattr(apple, "scene", lambda p: scene(int(p.stem)))
    complete, hits = keeper_ratings(records, db, mode="apple-highlights")
    assert len(complete) == 6 and hits == 5


def test_cli_applies_a_separate_budget_and_order_in_each_folder(
    photos, monkeypatch, tmp_path
):
    monkeypatch.setattr(apple, "scene", lambda p: scene(int(p.stem) % 3))
    dest = tmp_path / "out"
    result = CliRunner().invoke(
        app,
        [
            "triage",
            "-i",
            str(photos),
            "-o",
            str(dest),
            "--backend",
            "apple-highlights",
            "--per-folder",
            "--top",
            "1",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "API calls: 0" in result.output
    assert {p.resolve().name for p in dest.iterdir()} == {"0.png", "3.png"}


def test_unsupported_system_never_substitutes_a_different_model(tmp_path):
    with (
        patch.object(apple, "available", return_value=False),
        pytest.raises(ModelNotAvailableError),
    ):
        apple.scene(tmp_path / "photo.png")


def assessment(axis, rating=0.5):
    return curator.Assessment(
        score=rating, embedding=b64encode(scene(axis).embedding).decode()
    )


def test_editor_keeps_a_complete_stable_order_with_and_without_clocks(monkeypatch):
    # Isolate the diversity policy from the fitted preferences for particular axes.
    for block in ("CLIP", "VISION"):
        monkeypatch.setattr(f"photo_score.triage._editor_weights.{block}", (0.0,) * 768)
    keys = [f"p{i:02}" for i in range(100)]
    raw = {k: assessment(max(0, i - 1), 0.9 - i / 200) for i, k in enumerate(keys)}
    scenes = {k: scene(max(0, i - 1)) for i, k in enumerate(keys)}
    links = {}
    order = list(editor_priorities(raw, scenes, alternatives=links))
    assert sorted(order) == keys
    assert "p00" in order[:5] and "p01" not in order[:5]
    assert links == {"p01": "p00"}
    dated = {
        k: scenes[k].model_copy(update={"second": i * 86400})
        for i, k in enumerate(reversed(keys))
    }
    assert order == list(editor_priorities(raw, dated))
    assert editor_priorities(raw, scenes, cancelled=lambda: True) == {}
    assert editor_priorities({}, {}) == {}
    assert editor_priorities({"x": assessment(2)}, {"x": scene(3)}) == {"x": 1.0}
    assert list(
        editor_priorities(
            dict.fromkeys("cba", assessment(2)), dict.fromkeys("abc", scene(3))
        )
    ) == list("abc")
    with pytest.raises(ValueError):
        editor_priorities(raw, {})


def test_editor_reuses_cached_features_and_repairs_only_a_broken_vector(
    photos, monkeypatch
):
    db = cache.Cache()
    records = discover_images(photos)
    monkeypatch.setattr(
        apple, "assess", lambda _: pytest.fail("Unused aesthetics model ran")
    )

    def assess(path):
        return assessment(int(path.stem), 0.8 - int(path.stem) / 100)

    with patch.object(
        apple, "scene", side_effect=lambda p: scene(int(p.stem))
    ) as model:
        _, hits = keeper_ratings(records, db, assess)
        assert not hits and not model.called
        assert list(dict(saved_scores(records, db))) == ["Curator"]
        priorities, hits = keeper_ratings(records, db, mode="apple-editor")
        assert not hits and len(priorities) == model.call_count == len(records)
        assert dict(saved_scores(records, db))["Travel editor"] == priorities
        assert keeper_ratings(records[::-1], db, mode="apple-editor") == (priorities, 6)
        db.store_inference(
            records[0].image_id,
            curator.MODEL,
            curator.REVISION,
            {"score": 0.8, "embedding": "A" * 4096},
        )
        assert list(dict(saved_scores(records, db))) == ["Curator"]
        with patch.object(curator.Curator, "assess", side_effect=assess) as repaired:
            assert keeper_ratings(records, db, mode="apple-editor") == (priorities, 5)
            repaired.assert_called_once_with(records[0].file_path)
        assert model.call_count == 6
    monkeypatch.setattr(apple, "available", lambda: True)
    assert comparison_methods(
        "apple-editor", include_builtins=True, include_curator=True
    ) == ["Quick estimates", "Apple Vision"]


def test_editor_cli_preserves_separate_folder_rankings(photos, monkeypatch, tmp_path):
    db = cache.Cache()
    records = discover_images(photos)
    monkeypatch.setattr(apple, "scene", lambda p: scene(int(p.stem)))
    scores, _ = keeper_ratings(
        records,
        db,
        lambda p: assessment(int(p.stem)),
        mode="apple-editor",
        per_folder=True,
    )
    chosen = set()
    for folder in photos.iterdir():
        group = discover_images(folder)
        local, hits = keeper_ratings(group, db, mode="apple-editor")
        assert hits == 3 and local == {k: scores[k] for k in local}
        chosen.add(rank_photos(group, local, db).ordered[0].file_path.name)
    dest = tmp_path / "out"
    result = CliRunner().invoke(
        app,
        [
            "triage",
            "-i",
            str(photos),
            "-o",
            str(dest),
            "--backend",
            "apple-editor",
            "--per-folder",
            "--top",
            "1",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "API calls: 0" in result.output
    assert {p.resolve().name for p in dest.iterdir()} == chosen


def test_audit_counts_slots_once_and_never_credits_an_adjacent_frame():
    keys = [str(i) for i in range(20)]
    groups = {k: 0 if i < 3 else i for i, k in enumerate(keys)}
    vectors = {k: scene(groups[k]).vector() for k in keys}
    counts = count_edit(keys, {"2"}, vectors, groups)
    assert counts[5]["shown"] == 1 and counts[5]["hits"] == 0
    assert counts[10]["similar"] == counts[10]["burst_repeats"] == 1
    assert counts[10]["hits"] == 0
    assert counts[30]["hits"] == 1 and counts[30]["shown"] == 6
    assert counts[30]["similar"] == counts[30]["burst_repeats"] == 2
    assert counts[30]["met"] == 1
    assert count_edit(keys, set(), vectors, groups)[30]["met"] == 0
    with pytest.raises(ValueError):
        count_edit(keys[:-1], {"2"}, vectors, groups)


def siglip_features(axis, score=0.5):
    values = [0.0] * 1152
    values[axis] = 1.0
    embedding = b64encode(siglip.CHANNEL.pack(*values) * 3).decode()
    return siglip.Assessment(score=score, embedding=embedding)


def visual_features(axis):
    features = np.zeros((3, 2048), np.float32)
    features[:, axis] = 1
    return qwen_vision.Assessment.from_vectors(features)


def test_combined_edit_reuses_both_encoders_and_saved_only_never_infers(
    photos, monkeypatch, tmp_path
):
    db = cache.Cache()
    records = discover_images(photos)
    n = len(records)
    calls = []
    progress = []
    mode = "apple-siglip-qwen"
    monkeypatch.setattr(apple, "scene", lambda p: scene(int(p.stem)))

    def first(p):
        calls.append("siglip")
        return siglip_features(int(p.stem))

    def second(p):
        calls.append("qwen")
        return visual_features(int(p.stem))

    def run(**kwargs):
        return keeper_ratings(
            records,
            db,
            mode=mode,
            assess_siglip=first,
            assess_qwen_vision=second,
            progress=lambda i, total: progress.append((i, total)),
            **kwargs,
        )

    priorities, hits = run()
    assert len(priorities) == n and hits == 0
    assert calls == ["siglip"] * n + ["qwen"] * n
    assert progress == [(i, 2 * n) for i in range(2 * n)]
    calls.clear()
    assert run(saved_only=True) == (priorities, n)
    saved = dict(saved_scores(records, db))
    assert set(saved) == {"Travel editor · SigLIP", "Travel editor · SigLIP + Qwen"}
    assert saved["Travel editor · SigLIP + Qwen"] == priorities
    dest = tmp_path / "combined"
    args = [
        "triage",
        "-i",
        str(photos),
        "-o",
        str(dest),
        "--backend",
        mode,
        "--top",
        "2",
        "--saved-only",
    ]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    selected = rank_photos(records, priorities, db).ordered[:2]
    assert {p.resolve() for p in dest.iterdir()} == {
        r.file_path.resolve() for r in selected
    }
    db.store_inference(
        records[0].image_id,
        qwen_vision.MODEL,
        qwen_vision.REVISION,
        {"embedding": "A" * 16384},
    )
    assert set(dict(saved_scores(records, db))) == {"Travel editor · SigLIP"}
    with pytest.raises(ModelNotAvailableError, match="missing"):
        run(saved_only=True)
    assert not calls
    assert run() == (priorities, n - 1)
    assert calls == ["qwen"]


@pytest.mark.parametrize("missing", ["SigLIP", "Qwen Vision"])
def test_combined_cli_checks_unavailable_model_before_starting_the_other(
    photos, monkeypatch, tmp_path, missing
):
    monkeypatch.setattr(
        siglip.SiglipManager, "is_model_available", lambda self: missing != "SigLIP"
    )
    monkeypatch.setattr(
        qwen_vision.QwenVisionManager,
        "is_model_available",
        lambda self: missing != "Qwen Vision",
    )
    monkeypatch.setattr(siglip.Siglip, "assess", lambda *_: pytest.fail("ran SigLIP"))
    monkeypatch.setattr(
        qwen_vision.QwenVision, "assess", lambda *_: pytest.fail("ran Qwen Vision")
    )
    result = CliRunner().invoke(
        app,
        [
            "triage",
            "-i",
            str(photos),
            "-o",
            str(tmp_path / "combined"),
            "--backend",
            "apple-siglip-qwen",
            "--top",
            "2",
        ],
    )
    assert result.exit_code != 0
    assert f"Set up {missing}" in result.output


def test_combined_edit_retains_failures_and_supports_cancellation(photos, monkeypatch):
    db = cache.Cache()
    records = discover_images(photos)
    mode = "apple-siglip-qwen"
    monkeypatch.setattr(apple, "scene", lambda p: scene(int(p.stem)))

    def fail_one(p):
        if p == records[0].file_path:
            raise InvalidReview("No features")
        return visual_features(int(p.stem))

    results, hits = keeper_ratings(
        records,
        db,
        mode=mode,
        assess_siglip=lambda p: siglip_features(int(p.stem)),
        assess_qwen_vision=fail_one,
    )
    assert not hits
    assert set(results) == {r.image_id for r in records[1:]}
    assert set(dict(saved_scores(records, db))) == {"Travel editor · SigLIP"}
    checks = iter([False] * len(records) + [True])
    assert keeper_ratings(records, db, mode=mode, cancelled=lambda: next(checks)) == (
        {},
        0,
    )
    with pytest.raises(ValueError, match="Qwen features"):
        siglip_priorities({"x": siglip_features(0)}, {"x": scene(0)}, qwen={})


def test_visual_features_reject_incomplete_or_corrupt_inputs(tmp_path, monkeypatch):
    a = visual_features(0)
    assert a.vectors().dtype == np.float32
    with pytest.raises(ValueError):
        qwen_vision.Assessment.from_vectors(np.ones((2, 2048)))
    with pytest.raises(ValueError):
        qwen_vision.Assessment.from_vectors(np.zeros((3, 2048)))
    with pytest.raises(ValueError):
        qwen_vision.Assessment(embedding="x")
    monkeypatch.setattr(siglip, "supported", lambda: True)
    model = qwen_vision.QwenVision(qwen_vision.QwenVisionManager(tmp_path))
    with pytest.raises(ModelNotAvailableError, match="--qwen-vision"):
        model.load()
    monkeypatch.setattr(siglip, "supported", lambda: False)
    with pytest.raises(ModelNotAvailableError, match="Apple silicon"):
        model.load()
    for action, flags in [
        ("download", ["--qwen-vision"]),
        ("delete", ["--qwen-vision", "--siglip"]),
    ]:
        assert CliRunner().invoke(app, ["models", action, *flags]).exit_code != 0


def test_contrast_ignores_self_and_favors_better_nearby_alternatives():
    from math import log

    from photo_score.triage.editor import _contrast

    assert _contrast(0, [1.0], [1.0], [4.0]) == 0
    # Equal cosine, triple the weight of the better-rated alternative.
    row = [1.0, 0.9, 0.9]
    assert _contrast(0, row, [10000, 0, log(3)], [4, 1, 3]) == pytest.approx(1.5)
    assert _contrast(0, row, [-10000, 0, log(3)], [4, 1, 3]) == pytest.approx(1.5)
    assert _contrast(0, [1.0, 0.0, 0.9], [0, 0, 0], [4, 1, 3]) == pytest.approx(1.0)


def test_expanded_editor_uses_the_same_inputs_and_can_cancel_mid_comparison():
    from dataclasses import replace

    from photo_score.triage.editor import SiglipWeights

    zero = (0.0,) * 1152
    vision = (0.0,) * 768
    local = (0.0, 1.0, 0.0) + zero[3:]
    weights = SiglipWeights(0, zero, zero, zero, vision, (local, vision))
    data = {str(i): siglip_features(i) for i in range(3)}
    scenes = {str(i): scene(i) for i in range(3)}
    priorities = siglip_priorities(data, scenes, weights=weights)
    assert list(priorities) == ["1", "0", "2"]
    assert (
        siglip_priorities(dict(reversed(data.items())), scenes, weights=weights)
        == priorities
    )
    assert siglip_priorities({"1": data["1"]}, {"1": scenes["1"]}, weights=weights) == {
        "1": 1.0
    }
    checks = iter([False] * 6 + [True])
    assert not siglip_priorities(
        data, scenes, weights=weights, cancelled=lambda: next(checks)
    )
    wrong = replace(weights, nearby=(vision, vision))
    with pytest.raises(ValueError, match="feature size"):
        siglip_priorities(data, scenes, weights=wrong)


def test_linear_siglip_competition_and_stable_order():
    from photo_score.triage.editor import SiglipWeights

    logits = list(range(20))
    prior = _inclusion(logits)
    assert prior == sorted(prior)
    assert sum(prior) == pytest.approx(2)
    assert _inclusion([2, 2]) == pytest.approx([0.1, 0.1])
    zero = (0.0,) * 1152
    vision = (0.0,) * 768
    weights = SiglipWeights(0.111110844, zero, zero, zero, vision, (zero, vision))
    keys = [f"p{i:02}" for i in range(100)]
    scenes = {k: scene(max(0, i - 1)) for i, k in enumerate(keys)}
    raw = {k: siglip_features(max(0, i - 1), 0.9 - i / 200) for i, k in enumerate(keys)}
    alternatives = {}
    priorities = siglip_priorities(
        raw, scenes, alternatives=alternatives, weights=weights
    )
    assert sorted(priorities) == keys
    # The first two candidates are nearly tied and depict the same thing.
    # An unopposed view can lead the edit even before any frame is picked.
    assert list(priorities)[0] == "p02"
    assert list(priorities).index("p00") < list(priorities).index("p01")
    assert alternatives == {"p01": "p00"}
    assert (
        siglip_priorities(dict(reversed(raw.items())), scenes, weights=weights)
        == priorities
    )
    assert siglip_priorities(raw, scenes, cancelled=lambda: True) == {}
    assert siglip_priorities({}, {}) == {}
    assert siglip_priorities({"x": siglip_features(0)}, {"x": scene(3)}) == {"x": 1.0}
    with pytest.raises(ValueError):
        siglip_priorities(raw, {})


def test_siglip_replay_and_cli_need_no_optional_runtime(photos, monkeypatch, tmp_path):
    db = cache.Cache()
    records = discover_images(photos)
    monkeypatch.setattr(apple, "scene", lambda p: scene(int(p.stem)))
    monkeypatch.setattr(apple, "assess", lambda _: pytest.fail("Unused Apple rating"))
    monkeypatch.setattr(
        curator.Curator,
        "assess",
        lambda *_: pytest.fail("Unexpected Curator inference"),
    )
    monkeypatch.setattr(
        siglip.Siglip, "assess", lambda *_: pytest.fail("Unexpected SigLIP inference")
    )
    mode = "apple-siglip"

    def assess(img):
        return siglip_features(int(img.stem))

    priorities, hits = keeper_ratings(records, db, mode=mode, assess_siglip=assess)
    assert len(priorities) == 6 and hits == 0
    assert dict(saved_scores(records, db)) == {"Travel editor · SigLIP": priorities}
    assert keeper_ratings(records[::-1], db, mode=mode) == (priorities, 6)
    db.store_inference(
        records[0].image_id,
        siglip.MODEL,
        siglip.REVISION,
        {"score": 0.65, "embedding": "A" * 18432},
    )
    assert not list(saved_scores(records, db))
    assert keeper_ratings(records, db, mode=mode, assess_siglip=assess) == (
        priorities,
        5,
    )
    chosen = rank_photos(records, priorities, db).ordered[:2]
    dest = tmp_path / "edit"
    result = CliRunner().invoke(
        app,
        ["triage", "-i", str(photos), "-o", str(dest), "--backend", mode, "--top", "2"],
    )
    assert result.exit_code == 0, result.output
    assert "API calls: 0" in result.output
    assert {p.resolve().name for p in dest.iterdir()} == {
        p.file_path.name for p in chosen
    }


def test_siglip_validates_each_block_and_the_model_before_loading(
    tmp_path, monkeypatch
):
    good = siglip_features(1)
    raw = siglip.CHANNEL.pack(*([0.0] * 1152))
    broken = good.model_copy(
        update={"embedding": good.embedding[:12288] + b64encode(raw).decode()}
    )
    with pytest.raises(ValueError, match="feature vector"):
        broken.vectors()
    monkeypatch.setattr(siglip, "supported", lambda: True)
    manager = siglip.SiglipManager(tmp_path)
    net = siglip.Siglip(manager)
    with pytest.raises(ModelNotAvailableError, match="--siglip"):
        net.load()
    monkeypatch.setattr(manager, "is_model_available", lambda: True)
    with pytest.raises(ModelNotAvailableError, match="changed"):
        net.load()
    result = CliRunner().invoke(app, ["models", "delete", "--curator", "--siglip"])
    assert result.exit_code != 0
    assert "Choose either" in result.output
