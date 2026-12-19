"""A hindsight lower bound must hold even for the most favorable ties."""

from fractions import Fraction
from itertools import combinations, permutations

import pytest

from evals.selection.limits import required_slots, strictly_better


def test_strict_separation_includes_narrow_intervals_but_excludes_ties():
    assert strictly_better((0, 3), (3, 0), (2, 2))
    assert strictly_better((1, 1), (1, 1), (2, 2))
    assert not strictly_better((0, 3), (3, 0), (1, 2))
    assert not strictly_better((0, 1), (0, 2), (0, 3))
    n = 10**20
    assert strictly_better((0, n), (n, 0), (1, n))
    assert not strictly_better((0, n), (n, 0), (1, n - 1))


def test_a_compromise_can_precede_one_of_two_keepers_for_every_weight():
    orders = [list("axzb"), list("bxza")]
    assert required_slots(orders, ["a", "b"], 2) == {"singles": 3, "with_pairs": 3}
    assert required_slots(orders, ["a", "b"], 1)["with_pairs"] == 1


def test_forced_frames_are_never_reused_in_disjoint_pairs():
    orders = [list("uxav"), list("vxau")]
    # x always wins. One of u or v must beat a, but either can lose.
    assert required_slots(orders, ["a"], 1) == {"singles": 2, "with_pairs": 3}


@pytest.mark.parametrize(
    ("orders", "picks", "target"),
    [
        ([], ["a"], 1),
        ([["a", "a"]], ["a"], 1),
        ([["a", "b"], ["a", "c"]], ["a"], 1),
        ([["a"]], ["b"], 1),
        ([["a"]], ["a", "a"], 1),
        ([["a"]], ["a"], 2),
        ([["a"]], [], 0),
    ],
)
def test_incomplete_or_ambiguous_evidence_is_rejected(orders, picks, target):
    with pytest.raises(ValueError):
        required_slots(orders, picks, target)


def _all_blends(first, second, picks):
    """Enumerate both endpoints, every tie and one point in each open interval."""
    positions = {k: (first.index(k), second.index(k)) for k in first}
    crossings = {Fraction(0), Fraction(1)}
    for a, b in combinations(first, 2):
        x, y = (u - v for u, v in zip(positions[a], positions[b]))
        if x * y < 0:
            crossings.add(Fraction(y, y - x))
    points = sorted(crossings)
    samples = crossings.union((x + y) / 2 for x, y in zip(points, points[1:]))
    for w in samples:

        def score(key):
            x, y = positions[key]
            return x * w + y * (1 - w), key not in picks

        yield sorted(first, key=score)


def test_all_two_method_blends_of_four_images_with_any_two_picks():
    first = list("abcd")
    for second in permutations(first):
        for picks in combinations(first, 2):
            blends = list(_all_blends(first, second, picks))
            for needed in (1, 2):
                result = required_slots([first, list(second)], list(picks), needed)
                best = min(
                    sorted(order.index(k) + 1 for k in picks)[needed - 1]
                    for order in blends
                )
                assert needed <= result["singles"] <= result["with_pairs"] <= best
