"""What the two extended edits can tell us without changing the targets."""

import pytest

from evals.selection import edit_tiers, support


def sample():
    return {
        "trip": (
            list(range(1, 11)),
            list(range(3, 13)),
            list(range(3, 33)),
            list(range(2, 32)),
        )
    }


def test_agreement_does_not_change_the_denominator():
    out = edit_tiers.compare(sample(), {"trip": list(range(11, 41))})
    no, one, both = out["by_number_of_other_shortlists"]
    assert [r["choices"] for r in (no, one, both)] == [1, 1, 18]
    assert [r["missed"] for r in (no, one, both)] == [1, 1, 16]
    assert both["missed_by_other_top_ten_votes"] == [0, 0, 16]
    assert both["distinct_missed"] == both["both_references_missed"] == 8
    assert both["strongest_missed"] == 8
    assert out["app_trips_by_edits_at_nine"] == [1, 0, 0]
    assert out["independent_lists_passing_when_app_fails"] == [0, 1, 1]


def test_requires_matching_distinct_positions():
    with pytest.raises(ValueError):
        edit_tiers.compare(sample(), {"other": list(range(1, 31))})
    with pytest.raises(ValueError):
        edit_tiers.compare(sample(), {"trip": [1] * 30})


def test_matches_independent_loaders_and_all_earlier_counts():
    panels, _ = support.panels()
    app = support.ranked_shortlists()
    result = edit_tiers.report()
    assert result == edit_tiers.compare(panels, {k: app[k] for k in panels})
    assert result["app_trips_by_edits_at_nine"] == [40, 49, 52]
    assert result["independent_lists_passing_when_app_fails"] == [15, 55, 59]
    rows = result["by_number_of_other_shortlists"]
    assert [r["choices"] for r in rows] == [80, 325, 2415]
    assert [r["found"] for r in rows] == [29, 206, 2155]
    assert [r["strongest_missed"] for r in rows] == [6, 28, 62]
    assert sum(r["distinct_missed"] for r in rows) == 366
    assert sum(r["both_references_missed"] for r in rows) == 64
