"""Experiments at small budgets must preserve the main recall comparison."""

from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from evals.selection import repetitions, shortlist  # noqa: E402


def album():
    return SimpleNamespace(
        ids=[f"{i:03d}" for i in range(100)],
        similarities=[np.eye(100), np.eye(100)],
    )


def test_votes_use_all_available_training_edits_without_the_test_trips():
    votes = shortlist.targets()
    assert set(votes) == set(repetitions.trips())
    assert len(votes) == 429
    for row in votes.values():
        strong, chosen = row.T
        assert strong.sum() == pytest.approx(5)
        assert np.sqrt(chosen).sum() == pytest.approx(10)
        assert np.all(strong <= np.sqrt(chosen))
        assert np.all((0 <= row) & (row <= 1))
    for k, n in [("dev-01", 5), ("u001", 3), ("v001", 2)]:
        counts = votes[k][:, 0] * n
        assert np.allclose(counts, np.rint(counts))


def test_short_edit_keeps_the_protected_photos_and_uses_both_ratings():
    a = album()
    original = list(reversed(a.ids))
    scores = np.stack([-np.arange(100), np.arange(100)], axis=-1).astype(float)
    result = shortlist.order(a, original, scores)
    assert result[:5] == a.ids[85:90]
    assert result[5:15] == original[:10]
    for size in range(15, 101):
        assert set(result[:size]) == set(original[:size])
    assert result[15:] == original[15:]


def test_short_edit_penalizes_nearly_identical_views():
    a = album()
    scores = np.zeros((100, 2))
    original = a.ids.copy()
    assert shortlist.order(a, original, scores) == original
    a.similarities[0][:2, :2] = 1
    assert shortlist.order(a, original, scores)[:5] == [
        original[i] for i in (0, 2, 3, 4, 5)
    ]
    assert a.ids == original


def test_reject_incomplete_order_and_invalid_scores():
    a = album()
    scores = np.ones((100, 2))
    with pytest.raises(ValueError, match="complete ranking"):
        shortlist.order(a, [a.ids[1], *a.ids[1:]], scores)
    with pytest.raises(ValueError, match="two finite"):
        shortlist.order(a, a.ids, scores[:, :1])
    scores[-1, -1] = np.nan
    with pytest.raises(ValueError, match="two finite"):
        shortlist.order(a, a.ids, scores)


def test_exclude_the_whole_outer_fold_and_amsterdam_from_the_fit(monkeypatch):
    data = {
        key: SimpleNamespace(fold=fold)
        for key, fold in [
            ("ams", 0),
            ("dev", 0),
            ("train", 1),
            ("test", 2),
            ("extra", 2),
        ]
    }
    visits = []

    def spy(j):
        def features(sample, key):
            visits.append((key, j))
            assert data[key] is sample
            return np.zeros((100, 3))

        return SimpleNamespace(features=features)

    monkeypatch.setattr(shortlist.fit_visual, "vectors", lambda key, _: key)
    fields = {frozenset({j, 2}): spy(j) for j in [0, 1]}
    votes = {key: np.full((100, 2), 0.1) for key in ["dev", "train"]}
    result = shortlist.fit(data, fields, votes, 2)
    assert visits == [("dev", 0), ("train", 1)]
    assert np.array_equal(result, np.zeros((3, 2)))
