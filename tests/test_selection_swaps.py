"""Only distinct, one-for-one replacements can fit the original budget."""

from itertools import permutations

import pytest

from evals.selection.swaps import diagnose, maximum_swaps


def test_every_three_by_three_choice_against_all_assignments():
    # A greedy swap can consume another keeper's only eligible slot.
    assert maximum_swaps([[0, 1], [0]]) == 2
    assert maximum_swaps([[], [2], [2], [2]]) == 1
    assert maximum_swaps([]) == 0
    for mask in range(1 << 9):
        choices = [[j for j in range(3) if mask & (1 << (i * 3 + j))] for i in range(3)]
        exhaustive = max(
            sum(j in choices[i] for i, j in enumerate(assignment))
            for assignment in permutations(range(3))
        )
        assert maximum_swaps(choices) == exhaustive


def test_a_nearby_hit_cannot_be_spent_twice_and_swaps_cannot_chain():
    np = pytest.importorskip("numpy")
    ids = list("abcdefghij")
    picks = list("adef")
    groups = [["a", "d"], ["b", "e", "f"], *[[k] for k in "cghij"]]
    similarities = np.eye(10)
    # A is already a keeper. E and F both need B. Only the lowest
    # similarity threshold permits E to use C and release B for F.
    for i, j, v in [
        (0, 3, 0.97),
        (1, 4, 0.90),
        (1, 5, 0.85),
        (2, 4, 0.80),
        (3, 4, 0.99),
    ]:
        similarities[i, j] = similarities[j, i] = v
    result = diagnose(ids, picks, ids, groups, similarities)
    assert result == {
        "budget": 3,
        "picks": 4,
        "hits": 1,
        "needed": 4,
        "misses_with_neighbor": 3,
        "swaps": {"detected_group": 1, "0.90": 1, "0.85": 1, "0.80": 2},
    }
    assert diagnose(ids, ["a", "b"], ids, groups, similarities)["swaps"]["0.80"] == 0
    with pytest.raises(ValueError, match="complete"):
        diagnose(ids, picks, ids[:-1], groups, similarities)
