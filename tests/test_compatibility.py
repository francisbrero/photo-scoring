"""Agreement diagnostics must retain exact frames and both original targets."""

from itertools import combinations
from random import Random

import pytest

from evals.selection.compatibility import audit, minimum_reviews


def test_minimum_with_a_locked_opening_matches_enumeration():
    rng = Random(20261220)
    order = list(range(1, 16))
    for _ in range(40):
        panel = [rng.sample(order, 10) for _ in range(5)]
        opening = rng.sample(order, 7) + [95, 98]
        rest = set(order).difference(opening)
        best = next(
            n
            for n in range(len(rest) + 1)
            for extra in combinations(rest, n)
            if all(
                len(set(edit).intersection(opening + list(extra))) >= 9
                for edit in panel
            )
        )
        assert minimum_reviews(panel, opening) == len(opening) + best


def test_skip_distinct_frames_or_one_shared_frame():
    panel = [list(range(1, 11)), list(range(2, 12))]
    assert minimum_reviews(panel, []) == 9
    assert minimum_reviews(panel, [1, 11]) == 10
    assert minimum_reviews(panel, list(range(1, 12))) == 11


@pytest.mark.parametrize("opening", [[1, 1], [True], [101]])
def test_invalid_opening(opening):
    with pytest.raises(ValueError):
        minimum_reviews([list(range(1, 11))], opening)


def test_other_votes_do_not_change_either_denominator():
    result = audit()
    rows = result["picks_by_other_votes"]
    assert sum(r["picks"] for r in rows) == 141 * 2 * 10
    assert sum(r["found"] for r in rows) == 2333
    assert rows[0] == {"picks": 454, "found": 271}
    assert rows[3] == {"picks": 1178, "found": 1120}
    assert result["unanimous_frames"] == 522
    assert result["unanimous_found"] == 502
    assert result["trips_passing_all_five"] == 21
    assert result["trips_needing_more_than_30_for_every_pick"] == 3
    assert result["max_reviews_needed_for_nine_each"] == 27
    assert result["low_support_misses_needed_for_nine_each"] == 130
