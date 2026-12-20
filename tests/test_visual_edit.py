"""Image-only travel study checks. No external weights or albums required."""

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from evals.selection import contenders, fit_visual, visual_edit, visual_features  # noqa: E402
from evals.selection.fit_contenders import Example  # noqa: E402
from evals.selection.fit_editor import _loss  # noqa: E402


def test_visual_inputs_and_repeats_keep_the_original_edits():
    from evals.selection import repeatability, visual_audit

    original = visual_audit.answers()
    repeats = repeatability.repeat_edits(visual=True)
    assert len(original) == 13
    assert original.keys() == repeats.keys() == visual_audit.manifest().keys()
    assert original.keys().isdisjoint(repeatability.repeat_edits(second_pass=True))
    lines = []
    summary = []
    for key, row in repeats.items():
        first = {name: choices[:10] for name, choices in row.items()}
        lines.append(f'  "{key}": {json.dumps(first)}')
        summary.append(
            repeatability.compare(original[key]["primary"], row, list(range(1, 11)))
        )
    locked = "{\n" + ",\n".join(lines) + "\n}\n"
    assert hashlib.sha256(locked.encode()).hexdigest() == (
        "ae125153858cff3c28d333c8e8d4bb2f1acfb48771c7186cc5548e5c2216dee5"
    )
    assert sum(row["unanimous"]["picks"] for row in summary) == 63
    for label, totals in {
        "same": (45, 90, 124, 12),
        "shuffled": (39, 81, 114, 8),
    }.items():
        assert (
            tuple(
                sum(row[label][metric] for row in summary)
                for metric in ("best_five", "shared_ten", "hits", "passed")
            )
            == totals
        )


def test_frozen_visual_model_only_contains_numeric_parameters():
    from evals.selection import visual_audit as audit

    digest = hashlib.sha256(audit.MODEL.read_bytes()).hexdigest()
    assert digest == "80df3ef66d0a1717bb19c069bbd18c302c0b558b04c4a8210eba59dfbf5dc393"
    model = visual_edit.VisualEdit.load(audit.MODEL)
    values = list(vars(model).values())
    assert [v.shape for v in values] == [(6145,)] * 4 + [(128, 4224), (128,), (381, 2)]
    assert all(v.dtype.kind == "f" and np.isfinite(v).all() for v in values)


def test_fresh_comparison_requires_every_trip_for_the_goal(monkeypatch):
    from evals.selection import visual_audit as audit

    ids = [str(i).zfill(3) for i in range(100)]
    trips = {k: [SimpleNamespace(image_id=i) for i in ids] for k in ("z033", "z034")}
    edits = {k: {"primary": list(range(1, 11))} for k in trips}

    def order(n):
        return ids[:n] + ids[10:] + ids[n:10]

    results = {
        audit.CONTROL: {k: order(3) for k in trips},
        audit.BASELINE: {k: order(7) for k in trips},
        audit.CANDIDATE: {"z033": order(8), "z034": order(10)},
    }
    monkeypatch.setattr(audit, "manifest", lambda: {})
    monkeypatch.setattr(audit, "answers", lambda: edits)
    monkeypatch.setattr(audit.editor, "load_trips", lambda _folders: trips)
    monkeypatch.setattr(audit, "orders", lambda *_args: results)
    study = audit.run()
    assert study["passed_release_checks"]
    assert not study["met_recall_goal"]  # Pooled recall is exactly 90%.
    results[audit.CANDIDATE]["z033"] = order(9)
    assert audit.run()["met_recall_goal"]
    results[audit.CANDIDATE]["z033"] = ids[5:10] + ids[:5] + ids[10:]
    assert not audit.run()["passed_release_checks"]
    edits.pop("z033")
    with pytest.raises(ValueError, match="single frozen reference"):
        audit.run()


@pytest.fixture
def vectors():
    raw = np.random.default_rng(42).standard_normal((100, 3, 2048), dtype=np.float32)
    return raw / np.linalg.norm(raw, axis=2, keepdims=True)


def test_visual_features_are_sealed_to_the_complete_input(tmp_path, vectors):
    ids = [f"{i:064x}" for i in range(100)]
    dest = tmp_path / "example.npz"
    visual_features.save(dest, ids, vectors)
    np.testing.assert_allclose(visual_features.read(dest, ids), vectors, atol=6e-5)
    with pytest.raises(FileExistsError):
        visual_features.save(dest, ids, vectors)
    for wrong in [ids[:-1], ids[::-1], [*ids[:-1], "new"]]:
        with pytest.raises(ValueError, match="match"):
            visual_features.read(dest, wrong)
    with pytest.raises(ValueError, match="distinct"):
        visual_features.save(tmp_path / "broken.npz", ids[:-1], vectors[:-1])
    with pytest.raises(ValueError, match="distinct"):
        visual_features.save(tmp_path / "broken.npz", [ids[0]] * 100, vectors)
    with pytest.raises(ValueError, match="Invalid"):
        visual_features.save(tmp_path / "broken.npz", ids, vectors * 0.1)
    assert list(tmp_path.iterdir()) == [dest]


def test_visual_fit_uses_the_second_edit_only_in_the_correct_branch():
    row = np.arange(60)[:, None]
    sample = Example(None, {}, (row,), 3)  # Only the sequence matters here.
    converted = fit_visual.first_extension(sample)
    np.testing.assert_array_equal(converted.steps[0].ravel(), np.r_[0:40, 20:40])
    np.testing.assert_array_equal(sample.steps[0].ravel(), np.arange(60))
    extra = replace(sample, training_only=True)
    assert fit_visual.first_extension(extra) is extra
    with pytest.raises(ValueError, match="Both"):
        fit_visual.first_extension(replace(sample, steps=(row[:40],)))


def test_training_extension_can_preserve_the_original_quadratic_fit():
    data = {
        key: Example(None, {}, (), fold, key[0] in "uv")
        for key, fold in [
            ("ams", 0),
            ("x001", 0),
            ("x002", 1),
            ("u001", 2),
            ("v001", 1),
            ("v002", 3),
        ]
    }
    training = fit_visual.fit_contenders.training_items(data, {1})
    fixed = fit_visual.quadratic_samples(training, keep_quadratic=True)
    larger = fit_visual.quadratic_samples(training, keep_quadratic=False)
    assert fixed == [data["x001"], data["u001"]]
    assert larger == [*fixed, data["v002"]]


def test_visual_projection_and_comparisons_are_independent_of_order(vectors):
    rng = np.random.default_rng(8)
    quality = rng.uniform(size=100)
    core = rng.normal(size=(100, 212))
    weights = rng.normal(size=6145)
    x = visual_edit.design(quality, vectors)
    assert x.shape == (100, 6145)
    parts = visual_edit.project(x, weights)
    np.testing.assert_allclose(parts.sum(axis=1), x @ weights, atol=1e-10)
    readout = visual_edit.context(core, parts, vectors)
    assert readout.shape == (100, 381)
    assert np.isfinite(readout).all()
    order = rng.permutation(100)
    shuffled = visual_edit.context(core[order], parts[order], vectors[order])
    np.testing.assert_allclose(shuffled, readout[order], atol=1e-4)


def test_visual_model_round_trip_uses_no_editor_answers(vectors, tmp_path):
    rng = np.random.default_rng(43)
    weights = rng.normal(size=(4, 6145))
    ids = [f"{i:03}" for i in range(100)]

    def similarity():
        x = contenders.unit(rng.normal(size=(100, 80)))
        return x @ x.T

    album = contenders.Album(
        ids,
        rng.normal(size=(100, 6145)) * 0.01,
        [similarity() for _ in range(4)],
        rng.uniform(size=100),
        np.zeros(100),
    )
    model = visual_edit.VisualEdit(
        *weights,
        rng.normal(size=(8, 4224)).astype("f2"),
        np.ones(8),
        rng.normal(size=(381, 2)),
    )
    loaded = tmp_path / "model.npz"
    model.save(loaded)
    expected = model.order(album, vectors)
    assert sorted(expected) == ids
    assert visual_edit.VisualEdit.load(loaded).order(album, vectors) == expected
    with pytest.raises(FileExistsError):
        model.save(loaded)


def test_pairwise_comparisons_ignore_trip_offsets_and_match_the_gradient():
    rng = np.random.default_rng(16)
    ratings = rng.normal(size=(4, 100))
    labels = np.zeros_like(ratings)
    labels[:, :5] = 1.0
    labels[:, 5:15] = 0.5
    objective, grad = fit_visual.preferences(ratings, labels)
    shifted, shifted_grad = fit_visual.preferences(
        ratings + np.arange(4)[:, None], labels
    )
    np.testing.assert_allclose(shifted_grad, grad)
    np.testing.assert_allclose(grad.sum(axis=1), 0, atol=1e-12)
    assert shifted == pytest.approx(objective)
    direction = rng.normal(size=ratings.shape)
    steps = [
        fit_visual.preferences(ratings + s * direction, labels)[0]
        for s in (-1e-6, 1e-6)
    ]
    assert (steps[1] - steps[0]) / 2e-6 == pytest.approx(
        np.sum(direction * grad), abs=1e-7
    )
    features = np.stack([ratings, labels], axis=2)
    weights = fit_visual.calibrate(features, labels)
    assert weights.shape == (2, 2)
    assert (weights[1] > 0).all()
    with pytest.raises(ValueError, match="two ten-photo edits"):
        fit_visual.calibrate(features, np.ones_like(labels))
    with pytest.raises(ValueError, match="predictors"):
        fit_visual.calibrate(features[:1], labels)


def test_small_float_design_matches_the_double_precision_loss():
    rng = np.random.default_rng(3)
    x = rng.normal(size=(4, 10, 16)).astype(np.float32)
    w = rng.normal(size=18)
    args = (
        np.repeat(np.arange(4), 2),
        np.eye(10, dtype=bool)[:8],
        np.zeros((8, 10), dtype=bool),
        rng.uniform(size=(8, 10, 2)),
        np.ones((8, 1)),
    )
    loss, grad = _loss(w, x, *args)
    expected, ref = _loss(w, x.astype(float), *args)
    assert loss == pytest.approx(expected, rel=1e-6)
    np.testing.assert_allclose(grad, ref, rtol=1e-5, atol=2e-6)


def test_patch_order_and_extreme_aspects():
    pytest.importorskip("mlx.core")
    from PIL import Image

    from photo_score.inference.local._qwen_image import patches, tile_order

    assert tile_order(2, 4).tolist() == [0, 1, 4, 5, 2, 3, 6, 7]
    for size in [(1, 1), (288, 192), (16, 1000), (1600, 1)]:
        h, w, p = patches(Image.new("L", size, 255))
        assert 0 < h <= 36 and 0 < w <= 36
        assert h % 2 == w % 2 == 0 and p.shape == (h * w, 1536)
        np.testing.assert_array_equal(np.array(p), 1)
