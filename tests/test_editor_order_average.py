from itertools import combinations, permutations
import math
import numpy as np
import pytest

from evals.selection.order_average import Shortlist


def _trial(n, k, seed):
    rng = np.random.default_rng(seed)
    score = rng.normal(size=n)
    fixed = rng.choice([0.0, 0.03, 0.9], size=n)
    add = rng.choice([0.0, 0.05, 0.1, 0.4, 0.7], size=(n, n))
    peaks = rng.random((2, n, n))
    prior = rng.random((2, n))
    weight = rng.random((2, k)) * 2
    forbidden = np.zeros((n, n), dtype=bool)
    forbidden[0, 2] = forbidden[2, 0] = True
    return score, fixed, add, peaks, prior, weight, forbidden


def _direct(arrays, order):
    score, base, add, peaks, prior, w, block = arrays
    total = 0.0
    for j, i in enumerate(order):
        if any(block[i, h] for h in order[:j]):
            return -math.inf
        cost = (base[i] + sum(add[i, h] for h in order[:j])) ** (2 / 3) / 4
        max_cost = sum(
            w[t, j] * max([prior[t, i], *(peaks[t, i, h] for h in order[:j])])
            for t in range(len(peaks))
        )
        total += score[i] - cost - max_cost
    return total


@pytest.mark.parametrize(
    ("k", "seed"), [(1, 12), (2, 121), (3, 17), (4, 288), (5, 112)]
)
def test_average_matches_all_orders_and_bound_is_valid(k, seed):
    arrays = _trial(7, k, seed)
    originals = [a.copy() for a in arrays]
    case = Shortlist(*arrays)
    winners = {}
    edges = {rule: case.edge_bound(rule) for rule in ("mean", "midpoint", "pairs")}
    for group in combinations(range(7), k):
        exact = case.value(group)
        direct = np.mean([_direct(arrays, p) for p in permutations(group)])
        assert direct == pytest.approx(exact, abs=1.0e-11)
        assert case.value(group[::-1]) == exact
        assert case.value(group, "midpoint") <= exact + 1e-12
        if not math.isfinite(exact):
            continue
        for rule, bound in edges.items():
            value = case.value(group, rule)
            ceiling = sum(case.merit[i] for i in group) - sum(
                bound[i, j] for i, j in combinations(group, 2)
            )
            assert ceiling >= value - 1.0e-12
            if rule == "pairs":
                assert ceiling == pytest.approx(value, abs=1.0e-12)
            if value > winners.get(rule, (-math.inf, None))[0]:
                winners[rule] = (value, group)
    for rule, (value, group) in winners.items():
        result = case.choose(rule, tuple(range(7 - k, 7)))
        assert result.photos == group and result.utility == value
        assert case.choose(rule).photos == group
    for new, old in zip(arrays, originals, strict=True):
        np.testing.assert_equal(new, old)


def test_maximum_and_rank_are_dependent():
    case = Shortlist(
        np.zeros(2),
        np.zeros(2),
        np.zeros((2, 2)),
        np.array([[[0.0, 1.0], [0.0, 0.0]]]),
        np.zeros((1, 2)),
        np.array([[10.0, 2.0]]),
        np.zeros((2, 2), bool),
    )
    # Only one of the two orders incurs a charge. Its affected photo is second.
    assert case.value((0, 1)) == -1


def test_ties_and_forbidden_pairs():
    a = list(_trial(5, 3, 200))
    for x in a[:-1]:
        x.fill(0)
    case = Shortlist(*a)
    for rule in ("mean", "midpoint", "pairs"):
        assert case.choose(rule, (1, 3, 4)).photos == (0, 1, 3)
    a[-1].fill(True)
    with pytest.raises(ValueError, match="compatible"):
        Shortlist(*a).choose()


def test_saturation_changes_the_best_set():
    # The first three photos overlap. Multiple overlaps can partially explain
    # one another, so charging for every pair separately is more conservative.
    x = np.array([2.0, 2.0, 1.0, 0.55])
    d = np.zeros((4, 4))
    d[:3, :3] = 1
    case = Shortlist(
        x,
        np.zeros(4),
        d,
        np.zeros((1, 4, 4)),
        np.zeros((1, 4)),
        np.zeros((1, 3)),
        np.zeros((4, 4), bool),
    )
    assert case.choose("pairs").photos == (0, 1, 3)
    assert case.choose("mean").photos == (0, 1, 2)


@pytest.mark.parametrize("index", [0, 1, 2, 3, 4, 5, 6])
def test_bad_problem_is_rejected(index):
    arrays = list(_trial(5, 3, 286))
    if index == 6:
        arrays[index][1, 0] = True
    elif index == 0:
        arrays[index][0] = np.inf
    else:
        arrays[index].flat[0] = -1
    with pytest.raises(ValueError):
        Shortlist(*arrays)


def test_invalid_group_or_rule():
    case = Shortlist(*_trial(5, 3, 900))
    for group in [(1, 2), (0, 0, 1), (3, 4, 5)]:
        with pytest.raises(ValueError):
            case.value(group)
    with pytest.raises(ValueError):
        case.choose("other")
