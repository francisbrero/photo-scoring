"""An edit under test can never supply votes in its own comparison."""

import pytest

from evals.selection import support


def test_support_from_three_others_excludes_the_answer():
    panel = (
        list(range(1, 11)),
        list(range(2, 12)),
        list(range(3, 33)),
        list(range(4, 34)),
    )
    report = support.compare({"trip": panel}, {"trip": list(range(2, 32))})
    assert report["edits"]["primary"] == {
        "union_hits": 9,
        "union_at_nine": 1,
        "app_hits": 9,
        "app_at_nine": 1,
        "filled_hits": 9,
        "filled_at_nine": 1,
    }
    assert report["edits"]["repeat"]["union_hits"] == 10
    assert report["other_votes"][0] == 1
    assert report["app_found"][0] == 0


def test_vote_fractions_and_thresholds_use_the_same_editors():
    panel = (
        list(range(1, 11)),
        list(range(2, 12)),
        list(range(3, 33)),
        list(range(4, 34)),
    )
    y = support.targets(panel)
    assert y[0] == [0.25, 0.25, 0]
    assert y[2] == [0.75, 0.75, 0.5]
    assert y[3] == [1, 1, 1]
    assert y[5] == [0.75, 1, 1]
    levels = [support.targets(panel, i) for i in range(1, 5)]
    for j in range(100):
        for size in range(3):
            assert y[j][size] == sum(row[j][size] for row in levels) / 4
        assert all(row[j][2] == y[j][2] for row in levels)
    with pytest.raises(ValueError):
        support.targets(panel, 0)
    with pytest.raises(ValueError):
        support.targets(panel[1:])
    with pytest.raises(ValueError):
        support.targets(([1] * 10, *panel[1:]))


def test_frozen_support_counts_and_budget():
    dev, extra = support.panels()
    assert "ams" not in dev.keys() | extra.keys()
    assert len(dev) == 141 and len(extra) == 288
    result = support.report()
    assert result["development"]["other_votes"] == [462, 536, 614, 1208]
    assert result["development"]["app_found"] == [280, 416, 536, 1158]
    assert result["development"]["without_scene_penalties"] == {
        "unanimous": 604,
        "unanimous_found": 579,
        "unanimous_gained": 1,
        "unanimous_lost": 11,
        "gained": 30,
        "lost": 66,
        "edits_at_nine": 137,
    }
    first, repeat = result["development"]["edits"].values()
    assert first["filled_hits"] == 1310 and repeat["filled_hits"] == 1294
    assert first["filled_at_nine"] == 120 and repeat["filled_at_nine"] == 116
    assert result["training"]["other_votes"] == [1020, 1096, 1310, 2334]
    for pool in result.values():
        sizes = pool["distinct_picks"]
        assert sum(sizes.values()) == pool["trips"] * 2
        assert 10 <= min(sizes) <= max(sizes) <= 30
    assert "app_found" not in result["training"]


def test_unanimous_counts_each_frame_once_and_requires_disjoint_additions():
    trips = {"trip": (list(range(1, 11)),) * 4}
    original = {"trip": list(range(2, 32))}
    result = support.scene_penalties(trips, original, {"trip": [1, *range(18, 32)]})
    assert result["unanimous_gained"] == 1
    assert result["gained"] == 2
    with pytest.raises(ValueError):
        support.scene_penalties(trips, original, {"trip": list(range(16, 31))})
    with pytest.raises(ValueError):
        support.scene_penalties(trips, original, {})
