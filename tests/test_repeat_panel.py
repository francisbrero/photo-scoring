"""Measure sensitivity to the reference without changing the app's shortlist."""

from collections import Counter
from itertools import product

import pytest

from evals.selection import repeat_panel


def test_distribution_counts_ties_as_different_edits():
    trips = [[7, 7, 9], [10, 4], [8, 9]]
    data = repeat_panel.distribution(trips, 26)
    totals = [sum(row) for row in product(*trips)]
    assert data["histogram"] == Counter(totals)
    assert data["draws"] == 12
    assert data["successes"] == sum(n >= 26 for n in totals)
    assert data["central_95"] == [min(totals), max(totals)]
    with pytest.raises(ValueError, match="one edit"):
        repeat_panel.distribution([[1], []], 1)


def test_hindsight_cannot_mix_methods_for_different_edits_on_one_trip():
    original = frozenset(range(1, 31))
    left = original - {29} | {31}
    right = original - {30} | {32}
    common = frozenset(range(1, 9))
    refs = [[common | {31, 40}, common | {32, 40}]]
    result = repeat_panel.summarize(30, (original,), {(left,), (right,)}, refs)
    assert result["app"]["hits"] == 16
    assert result["best_per_trip"]["hits"] == 17
    assert result["best_per_trip"]["all_pass"] == 0
    assert result["best_from_pool"]["hits"] == 18
    assert result["best_from_pool"]["all_pass"] == 1
    assert result["pool_cost"][3] == 32
    assert result["all_missed_by_votes"] == {2: 1}


def test_only_fixed_budget_recombinations_that_cover_all_possible_hits():
    original = frozenset(range(1, 31))
    panel = [frozenset(range(i, i + 10)) for i in (1, 11, 21, 31)]
    with pytest.raises(ValueError, match="exceeds"):
        repeat_panel.summarize(30, (original,), set(), [panel])
    with pytest.raises(ValueError, match="same review budget"):
        repeat_panel.summarize(30, (original - {1},), set(), [panel])


def test_frozen_panel_reproduces_control_and_counts_all_possible_draws():
    data = repeat_panel.replay()
    assert data["runs"] == 230 and data["trips"] == 16
    assert data["5"]["app"]["hits"] == 353 and data["10"]["app"]["hits"] == 826
    result = data["30"]
    assert result["decisions"] == 195
    assert result["app"] == {
        "hits": 1596,
        "at_nine": 94,
        "all_pass": 2,
        "different": 242,
        "unanimous": 51,
    }
    assert result["range"]["hits"][1] == 1611
    assert result["best_per_trip"]["hits"] == 1689
    assert result["best_from_pool"]["hits"] == 1748
    for name in ("passing", "hits"):
        assert sum(result[name]["histogram"].values()) == 12**16
    assert result["hits"]["successes"] == 4_743_163_287_144
    assert result["passing"]["successes"] == 0
