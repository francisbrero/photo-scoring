from itertools import product

import pytest

from evals.selection.repeat_pairs import Counts, Pair, compare, evaluate

MEASURES = ("visual", "caption", "content")


def test_ties_and_no_comparisons():
    assert compare([(3, True), (2, False), (2, True), (1, False)]) == Counts(3, 1, 4)
    assert compare([(2, True), (2, False)]).area == 0.5
    assert compare([(1, False)]).area is None
    assert compare([]).area is None


def test_count_ranks_matches_direct_pair_comparison():
    for ranks in product(range(3), repeat=5):
        labels = [True, False, False, True, True]
        pairs = list(product([ranks[i] for i in [0, 3, 4]], ranks[1:3]))
        assert compare(list(zip(ranks, labels, strict=True))) == Counts(
            sum(a > b for a, b in pairs), sum(a == b for a, b in pairs), 6
        )


def test_one_count_per_pair_and_within_trip_only():
    votes = {
        Pair("a", 1, 2): (True, True),
        Pair("a", 2, 4): (True, False),
        Pair("a", 4, 5): (False, False),
        Pair("b", 1, 2): (True, True),
        Pair("c", 1, 2): (False, False),
    }
    data = {
        "a": [[1, 2, 2, 1, 1], [2, 4, 1, 1, 2]],
        "b": [[1, 2, 1, 1, 2]],
        "c": [],
    }
    with pytest.raises(ValueError, match="Missing"):
        evaluate(data, votes, MEASURES)
    result = evaluate(data, votes, MEASURES, allow_subset=True)
    assert result["pairs"] == 3 and result["annotated"] == 5
    assert result["visual"]["both"]["auc"] == 0.75
    assert result["visual"]["both"]["within_auc"] == 1
    assert result["visual"]["both"]["trips_with_comparisons"] == 1
    assert result["caption"]["first"]["auc"] is None
    assert result["caption"]["both"]["auc"] == 0.5
    assert result["content"]["second"]["within_auc"] == 0


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [[1, 2, 1, 3, 1]],
        [[1, 2, 1, True, 1]],
        [[1, 2, 1, 1]],
        [[2, 1, 1, 1, 1]],
        [[1, 2, 1, 1, 1]] * 2,
    ],
)
def test_invalid_sets(rows):
    votes = {Pair("a", 1, 2): (False, True)}
    with pytest.raises(ValueError):
        evaluate({"a": rows}, votes, MEASURES)
    with pytest.raises(ValueError):
        evaluate({"b": rows}, votes, MEASURES)


def test_all_annotated_pairs_and_measures():
    votes = {Pair("a", 1, 2): (True, True), Pair("a", 1, 9): (False, True)}
    data = {"a": [[1, 2, 1, 2], [1, 9, 2, 1]]}
    for bad in [("same", "same"), ("pairs", "other"), ("annotated", "test"), ()]:
        with pytest.raises(ValueError):
            evaluate(data, votes, bad)
    result = evaluate(data, votes, ("low", "high"))
    assert result["low"]["both"]["auc"] == 0
    assert result["high"]["both"]["within_auc"] == 1
    assert result["high"]["second"]["auc"] is None
