"""Exercise tie handling, family weights, compression and album-size bounds."""

import numpy as np
import pytest

from evals.selection import pack_joint, rank_fusion
from photo_score.triage import coverage, opening_ensemble as ensemble


@pytest.mark.parametrize("size", [6, 16, 30, 100])
def test_median_preserves_reference_spacing_with_ties(size):
    votes = np.random.default_rng(size).integers(-4, 5, (9, size)).astype(float)
    expected = rank_fusion.combine(
        np.stack([votes, votes], axis=1), np.stack([votes[0], votes[0]])
    )["median-spacing"][0]
    scores = ensemble.median(votes)
    np.testing.assert_equal(scores, expected)
    idx = np.random.default_rng(42).permutation(size)
    np.testing.assert_allclose(
        ensemble.median(votes[:, idx]), scores[idx], atol=1.0e-12
    )


def test_constant_and_invalid_votes():
    rows = np.ones((9, 10))
    np.testing.assert_array_equal(ensemble.median(rows), 0.0)
    with pytest.raises(ValueError):
        ensemble.median(rows[:-1])
    rows[3, 2] = np.nan
    with pytest.raises(ValueError):
        ensemble.median(rows)


def test_each_family_counts_once(monkeypatch):
    weights = coverage.load()
    hints = np.ones((6, 66), np.float32)
    calls = []

    def fake_fit(w, seed, index, reference, extra):
        assert seed == index % 3 and reference is weights
        calls.append(index)
        return {"index": index}

    def fake_scores(w, x, s, h, variant):
        assert h.shape == (6, 132) and np.isfinite(h).all()
        before = w["index"] < 3 * (1 + 3 + 1 + 5 + 4 - 1)
        return np.tile(np.arange(6)[:, None], (1, 3)) * (1.0 if before else -1.0)

    monkeypatch.setattr(ensemble, "_fit", fake_fit)
    monkeypatch.setattr(ensemble.opening_network, "scores", fake_scores)
    x = np.zeros((6, 8), np.float16)
    sim = np.zeros((4, 6, 6), np.float16)
    rows = ensemble.families({}, weights, x, sim, hints)
    assert rows.shape == (9, 6)
    assert calls == list(range(-3, 90))
    assert (np.diff(rows[:5]) > 0).all() and (np.diff(rows[5:]) < 0).all()
    # Five families prefer the last photo although 17 of 31 variants prefer the first.
    assert ensemble.median(rows).argmax() == 5
    calls.clear()
    assert (
        ensemble.families({}, weights, x, sim, hints, cancelled=lambda: len(calls) >= 5)
        is None
    )
    assert len(calls) == 5


def test_linear_merit_and_stages_rounding():
    rng = np.random.default_rng(56)
    a = rng.normal(size=453)
    b = rng.normal(size=(708, 3))
    fields = rng.normal(size=(21, 453))
    extra = rng.normal(size=(21, 255)).astype("f")
    network = rng.normal(size=21)
    out = ensemble.merit(
        {"base_linear": a, "stage_linear": b}, np.tile(network, (9, 1)), fields, extra
    )
    shallow = coverage.standard(fields @ a)
    stage = coverage.standard(np.column_stack([fields, extra]).astype("f") @ b)
    deep = coverage.standard(stage.mean(1))
    np.testing.assert_allclose(
        out, 0.5 * coverage.standard(network) + 0.25 * (shallow + deep), atol=1.0e-13
    )


@pytest.mark.parametrize("size", [20, 100, 168, 512, 513, 997, 10000])
def test_bound_work_and_keep_every_eligible_photo(size):
    order = np.random.default_rng(23).permutation(size).tolist()
    ids = ensemble.sample(order)
    assert len(ids) == min(512, size)
    assert (np.diff(ids) > 0).all()
    assert ids.min() >= 0 and ids.max() < size and set(order[:30]) <= set(ids)


def test_compact_columns_and_unchanged_channel():
    rng = np.random.default_rng(75)
    base = rng.normal(size=(2048, 5)).astype("f")
    delta = rng.normal(size=base.shape).astype("f")
    delta[:, 0] = 0
    delta[:, 1] *= 0.0005
    numbers, scales = pack_joint.compress(base + delta, base)
    assert numbers.dtype == np.int16 and scales.dtype == np.float32
    assert (numbers[:, 0] == 0).all() and scales[0] == 0
    assert (np.max(abs(numbers), axis=0)[1:] == 32767).all()
    recovered = base + numbers * scales
    assert (np.abs(recovered - (base + delta)) <= scales * 0.5 + 1.0e-6).all()


def test_numeric_archive_requires_all_weights(tmp_path):
    p = tmp_path / "weights.npz"
    np.savez(p, steps=np.ones((90, 35)))
    with pytest.raises(ValueError, match="opening weights"):
        ensemble.load(p)


def test_large_album_does_not_decode_unsampled_measurements(monkeypatch):
    n = 853
    rng = np.random.default_rng(411)
    original = rng.permutation(n).tolist()
    subset = ensemble.sample(original)
    asked = []

    def lookup(keys, cache, cancelled):
        asked.extend(keys)
        return np.zeros((512, 255), np.float32)

    monkeypatch.setattr(ensemble.stage_affinity, "from_cache", lookup)
    fields = np.zeros((n, 453))
    fields[:, 0] = np.arange(n)
    data = coverage.Measurements(
        [rng.standard_normal((n, 5), dtype=np.float32) for _ in range(6)],
        np.zeros((n, 12)),
        fields,
        np.zeros((n, 66)),
    )

    def fake(w, ref, images, sims, hints, stop):
        assert images.shape == (512, 30)
        assert sims.shape == (4, 512, 512)
        assert hints.shape == (512, 66)
        return np.zeros((9, 512))

    monkeypatch.setattr(ensemble, "families", fake)
    w = {"base_linear": np.ones(453), "stage_linear": np.zeros((708, 3))}
    keys = [str(i) for i in range(n)]
    opening = ensemble.Opening(w, {})
    assert opening.estimate(keys, original, {}, data, lambda: True) is None
    assert asked == []
    scores = opening.estimate(keys, original, {}, data)
    assert asked == list(map(str, subset))
    assert np.isfinite(scores[original[:30]]).all()
    np.testing.assert_array_equal(np.flatnonzero(np.isfinite(scores)), subset)
    np.testing.assert_allclose(
        scores[subset], 0.25 * (subset - subset.mean()) / subset.std()
    )
    monkeypatch.setattr(ensemble, "families", lambda *a: None)
    assert opening.estimate(keys, original, {}, data) is None
