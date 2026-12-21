"""Check the direct comparison independently of the two sets of model weights."""

from copy import deepcopy

import pytest

from evals.selection import highlight_model as highlight


def example():
    row = list(range(1, 101))
    orders = {
        "sample": {
            "app": row,
            "base": row[10:] + row[:10],
            "adapter": row[::-1],
        }
    }
    answers = {"sample": {"first": row[:30], "second": row[26:56]}}
    return orders, answers


def test_recoveries_are_exact_and_each_edit_has_its_own_credit():
    reference = example()
    orders, answers = deepcopy(reference)
    result = highlight.evaluate(orders, answers)
    assert (orders, answers) == reference
    assert result["5"]["app"]["edit"] == [5, 0]
    assert result["10"]["app"]["hits"] == 10
    base = result["30"]["base"]
    assert base["edit"] == [0, 10]
    assert (base["gain"], base["lost"], base["missed"]) == (6, 10, 6)
    assert (base["passes"], base["both"], base["changes"]) == (1, 0, [-4])
    assert base["qualifies"] and not result["30"]["adapter"]["qualifies"]


def test_both_pilot_thresholds_are_inclusive_without_rounding():
    assert highlight.qualifies(320, 640, 0, 100)
    assert highlight.qualifies(300, 640, 40, 100)
    assert not highlight.qualifies(319, 640, 40, 101)
    assert not highlight.qualifies(319, 640, 0, 0)


def test_refuse_missing_albums_models_duplicates_and_out_of_range_ids():
    orders, answers = example()
    with pytest.raises(ValueError, match="exactly"):
        highlight.evaluate(orders, {})
    with pytest.raises(ValueError, match="adapter"):
        highlight.evaluate({"sample": {}}, answers)
    for value in (True, 2, 0, 101):
        orders["sample"]["app"][0] = value
        with pytest.raises(ValueError, match="one-based"):
            highlight.evaluate(orders, answers)


def test_new_pilots_cannot_swap_app_photos_even_if_all_hit_counts_are_identical():
    ranks = highlight.frozen_orders()
    assert highlight.compare_pilot(ranks, highlight.METHODS)["30"]["app"]["hits"] == 542
    app = ranks["u089"]["app"]
    app[-2], app[-1] = app[-1], app[-2]
    with pytest.raises(ValueError, match="same app rankings"):
        highlight.compare_pilot(ranks, highlight.METHODS)
    del ranks["u089"]
    with pytest.raises(ValueError, match="exactly"):
        highlight.compare_pilot(ranks, highlight.METHODS)


def test_frozen_highlight_pilot_matches_the_original_two_edits():
    sample = list(highlight.pilot())
    assert len(sample) == 32
    assert sample[:2] == ["u089", "v092"]
    assert sample[-2:] == ["v155", "v078"]
    rows = highlight.replay()
    expected = {
        "app": (134, 313, [266, 276], 0, 0, 31),
        "base": (46, 129, [158, 149], 36, 271, 1),
        "adapter": (46, 111, [157, 147], 35, 273, 0),
    }
    for method, (five, ten, hits, gained, lost, passed) in expected.items():
        assert rows["5"][method]["hits"] == five
        assert rows["10"][method]["hits"] == ten
        row = rows["30"][method]
        assert row["edit"] == hits
        assert row["gain"] == gained and row["lost"] == lost
        assert row["missed"] == 98 and row["passes"] == passed
        if method != "app":
            assert not row["qualifies"]
            assert row["worse"] == 32
