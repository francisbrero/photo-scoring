"""Rebuild joint opening targets on tiny synthetic panels, without any fitting."""

import numpy as np
import pytest

from evals.selection import joint_targets as joint


@pytest.fixture
def albums(monkeypatch):
    keys = ["ams", "dev-01", "u001", "v001"]
    monkeypatch.setattr(joint.repetitions, "trips", lambda: keys[1:])
    monkeypatch.setattr(joint, "_DEVELOPMENT", 2)
    original = np.zeros((len(keys), 100, 3), np.float32)
    for j, size in enumerate((5, 10, 30)):
        original[1:, :size, j] = 1
    return keys, original


def _panels():
    edits = {
        name: list(range(start, start + 30))
        for start, name in enumerate(("first", "second", "third", "fourth"), 1)
    }
    return {"u001": edits, "v001": edits}


def test_extra_votes_keep_development_intact_and_use_only_available_sheets(
    albums, monkeypatch
):
    keys, original = albums
    before = original.copy()
    monkeypatch.setattr(joint.votes, "training", _panels)
    sheet = {"sheet": list(range(5, 35))}
    sheets = {"dev-01": sheet, "u001": sheet}
    monkeypatch.setattr(joint.mosaic, "choices", lambda: sheets)
    for variant, counts in (("both", (2, 2)), ("four", (4, 4)), ("sheet", (5, 4))):
        labels, aux = joint.targets("votes", variant, keys, original)
        assert aux is None and labels.dtype == np.float32
        np.testing.assert_array_equal(labels[:2], before[:2])
        for row, n in zip(labels[2:], counts, strict=True):
            np.testing.assert_allclose(row[0], 1 / n)
            np.testing.assert_allclose(row.sum(axis=0), [5, 10, 30])
            assert row[5, 0] == pytest.approx((n - 1) / n)
            assert row[5, 1] == row[5, 2] == 1
    np.testing.assert_array_equal(original, before)


def test_support_omits_short_edits_at_thirty(albums, monkeypatch):
    short = list(range(1, 11))
    long = list(range(11, 41))
    dev = {"dev-01": (short, short, long, long)}
    extra = {key: tuple(row.values()) for key, row in _panels().items()}
    monkeypatch.setattr(joint.support, "panels", lambda: (dev, extra))
    labels, aux = joint.targets("support", "mean", *albums)
    assert aux is None and not labels[0].any()
    np.testing.assert_array_equal(labels[1, 0], [0.5, 0.5, 0])
    np.testing.assert_array_equal(labels[1, 10], [0.5, 0.5, 1])
    np.testing.assert_array_equal(labels[2:, 0], np.full((2, 3), 0.25))


def test_pair_sides_ties_and_per_reviewer_filters(albums, monkeypatch):
    pair = [[1, 11, 1, 5], [100, 12, 2, 6], "vsdr", "1L0R1T0L", "0R2L0L2T"]
    monkeypatch.setattr(joint, "_read", lambda name: {"u001": pair, "v001": pair})
    monkeypatch.setattr(joint.stories, "summarize", lambda rows: None)
    both = [[0, 2], [2, 0], [1, 0], [0, 1]]
    for variant, counts in (
        ("low", both),
        ("high", both),
        ("similar", [[0, 1], [1, 0], [0, 0], [0, 0]]),
        ("equal", [[0, 0], [2, 0], [1, 0], [0, 1]]),
    ):
        labels, aux = joint.targets("preference", variant, *albums)
        np.testing.assert_array_equal(labels, albums[1])
        assert aux.shape == (4, 20, 4) and aux.dtype == np.float32
        assert not aux[:2].any()
        np.testing.assert_array_equal(aux[2, :4, :2], np.array(pair[:2]).T - 1)
        np.testing.assert_array_equal(aux[2, :4, 2:], counts)


def test_reason_and_impact_votes_are_separate_and_unreviewed_photos_stay_empty(
    albums, monkeypatch
):
    panels = _panels()
    rows = {
        key: [[i, "C1", "C1"] for i in joint.reasons.sample(key, panel)]
        for key, panel in panels.items()
    }
    rows["u001"][0] = [1, "A0", "E2"]
    monkeypatch.setattr(joint.votes, "training", lambda: panels)
    monkeypatch.setattr(joint, "_read", lambda name: rows)
    for variant in joint.FAMILIES["reason"]:
        labels, aux = joint.targets("reason", variant, *albums)
        np.testing.assert_array_equal(labels, albums[1])
        assert aux.shape == (4, 100, 8) and aux.dtype == np.float32
        assert not aux[:2].any()
        np.testing.assert_array_equal(aux[2, 0], [0.5, 0, 0, 0, 0.5, 0.5, 0, 0.5])
        np.testing.assert_array_equal(aux[2, 1], [0, 0, 1, 0, 0, 0, 1, 0])
        assert np.count_nonzero(aux[2].sum(axis=1)) == 24


def test_unchanged_families_keep_the_release_votes_without_extra_labels(albums):
    for family in ("release", "budget", "represent", "context", "contrast"):
        for variant in joint.FAMILIES[family]:
            labels, aux = joint.targets(family, variant, *albums)
            assert aux is None
            np.testing.assert_array_equal(labels, albums[1])


def test_require_the_original_order_empty_pilot_and_complete_votes(albums):
    keys, original = albums
    with pytest.raises(ValueError, match="Unknown"):
        joint.targets("votes", "mean", *albums)
    with pytest.raises(ValueError, match="order"):
        joint.targets("release", "release", [*keys[:-1], "held-out"], original)
    for bad in (original.astype(float), original[:, :-1], np.zeros_like(original)):
        with pytest.raises(ValueError, match="votes"):
            joint.targets("release", "release", keys, bad)
    original[0] = original[1]
    with pytest.raises(ValueError, match="pilot"):
        joint.targets("release", "release", *albums)
