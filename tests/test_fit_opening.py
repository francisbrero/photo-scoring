"""Verify the role of the common album threshold and the repeated-pair rule."""

import hashlib
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from evals.selection import fit_opening, shortlist  # noqa: E402


def test_frozen_opening_contains_only_the_learned_coefficients(tmp_path):
    source = fit_opening.MODEL
    assert hashlib.sha256(source.read_bytes()).hexdigest() == (
        "c0c54c0f144a0fe091a75d1f9ccc1a2099b662781aa4b9c13d7bc44b954e65b7"
    )
    model = fit_opening.Opening.load(source)
    values = list(vars(model).values())
    assert [v.shape for v in values] == [(6145,)] * 3 + [(381, 2)]
    assert all(v.dtype.kind == "f" and np.isfinite(v).all() for v in values)
    copy = tmp_path / "edit.npz"
    model.save(copy)
    with pytest.raises(FileExistsError):
        model.save(copy)


def test_normalized_membership_and_derivative():
    rng = np.random.default_rng(42)
    scores = rng.normal(size=(4, 100)) * 3
    scores[0] = 0
    votes = (rng.random(scores.shape).argsort(axis=1) < 5).astype(float)
    _, p = fit_opening._center(scores)
    np.testing.assert_allclose(p.sum(axis=1), 5, atol=1e-8)
    np.testing.assert_allclose(p[0], 0.05)
    shift = np.array([3, -3000, 5, 800])[:, None]
    np.testing.assert_allclose(p, fit_opening._center(scores + shift)[1])
    direction = rng.normal(size=scores.shape)
    _, gradient = fit_opening.loss(scores, votes)
    np.testing.assert_allclose(gradient.sum(axis=1), 0, atol=1e-9)
    eps = 1e-5
    plus = fit_opening.loss(scores + eps * direction, votes)[0]
    minus = fit_opening.loss(scores - eps * direction, votes)[0]
    assert (plus - minus) / (2 * eps) == pytest.approx((gradient * direction).sum())


def test_ranker_uses_the_two_different_targets():
    x = np.zeros((3, 100, 2))
    x[:, :5, 0] = 1
    x[:, :10, 1] = 1
    y = x.copy()
    scores = x @ fit_opening.readout(x, y)
    assert scores[0, 1, 0] > scores[0, 7, 0] > scores[0, 20, 0]
    assert scores[0, 7, 1] > scores[0, 20, 1]
    y[0, :4, 0] = 0
    with pytest.raises(ValueError, match="five"):
        fit_opening.readout(x, y)


def test_new_repeated_pair_gets_a_penalty_once():
    vision, pooled = np.eye(100), np.eye(100)
    album = SimpleNamespace(
        ids=[f"{i:03d}" for i in range(100)], similarities=[vision, pooled]
    )
    scores = np.zeros((100, 2))
    scores[:15, 0] = np.arange(15, 0, -1)
    scores[9, 0] = 14.5
    # Similarity above 0.80 but below the earlier 0.86 threshold.
    vision[0, 9] = vision[9, 0] = 0.81
    assert album.ids[9] in shortlist.order(album, album.ids, scores)[:5]
    guarded = shortlist.order(album, album.ids, scores, protect=True)
    assert album.ids[9] not in guarded[:5]
    assert set(guarded[:15]) == set(album.ids[:15])
    assert guarded[15:] == album.ids[15:]
    # A pair already present in the starting five is exempt from the extra penalty.
    original = album.ids.copy()
    original[1], original[9] = original[9], original[1]
    assert album.ids[9] in shortlist.order(album, original, scores, protect=True)[:5]


def test_final_fit_still_excludes_each_training_trips_own_fold(monkeypatch):
    visits = []

    def spy(j):
        def features(_, key):
            visits.append((key, j))
            return np.zeros((100, 2))

        return SimpleNamespace(features=features)

    monkeypatch.setattr(shortlist.fit_visual, "vectors", lambda k, _: k)
    data = {
        "ams": SimpleNamespace(fold=0),
        "a": SimpleNamespace(fold=0),
        "b": SimpleNamespace(fold=1),
    }
    fields = {frozenset({j}): spy(j) for j in range(2)}
    votes = {k: np.full((100, 2), 0.05) for k in ("a", "b")}
    shortlist.fit(data, fields, votes, None, learn=fit_opening.readout)
    assert visits == [("a", 0), ("b", 1)]
