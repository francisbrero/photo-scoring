"""Independent enumeration of the robust five-photo comparison."""

from itertools import combinations
from statistics import mean, pstdev

import numpy as np
import pytest

from evals.selection.regret import choose_five


def brute_force(scores, pair_cost):
    values = {}
    for group in combinations(range(scores.shape[1]), 5):
        cost = sum(pair_cost[a, b] for a, b in combinations(group, 2))
        if np.isfinite(cost):
            values[group] = [float(sum(row[j] for j in group) - cost) for row in scores]
    optimum = [max(col) for col in zip(*values.values(), strict=True)]
    decision = {}
    for group, rows in values.items():
        gaps = sorted(m - r for m, r in zip(optimum, rows, strict=True))
        decision[group] = (
            mean(rows),
            mean(rows) - pstdev(rows),
            -max(gaps),
            -mean(gaps[-3:]),
        )
    return {
        method: max(decision, key=lambda group: decision[group][i])
        for i, method in enumerate(("mean", "stable", "worst", "tail"))
    }


@pytest.mark.parametrize("families", [3, 5, 9])
def test_scoring_and_costs_match_enumeration(families):
    rng = np.random.default_rng(families)
    for count in range(6, 12):
        scores = rng.normal(size=(families, count))
        cost = rng.random(size=(count, count))
        cost = (cost + cost.T) / 2
        cost[0, 1] = cost[1, 0] = np.inf
        expected = brute_force(scores, cost)
        assert choose_five(scores, cost) == expected
        assert choose_five(scores[::-1], cost) == expected
        assert choose_five(scores + 1, cost) == expected


def test_ties_and_blocked_pairs():
    scores = np.ones((9, 12))
    cost = np.zeros((12, 12))
    cost[3, 4] = cost[4, 3] = np.inf
    assert set(choose_five(scores, cost).values()) == {(0, 1, 2, 3, 5)}
    with pytest.raises(ValueError, match="No eligible"):
        choose_five(scores[:, :5], cost[:5, :5])


def test_negative_correlation_cancels_for_a_set():
    scores = np.array([[10, 0], [5, 5], [0, 10]], dtype=float)
    scores = np.column_stack((scores, np.full((3, 3), 9.0), np.full((3, 2), 4.5)))
    stable = choose_five(scores, np.zeros((7, 7)))["stable"]
    assert stable == (0, 1, 2, 3, 4)
    assert set(np.argsort(scores.mean(0) - scores.std(0))[-5:]) == {2, 3, 4, 5, 6}


def test_invalid_inputs():
    a, b = np.ones((4, 9)), np.zeros((9, 9))
    with pytest.raises(ValueError, match="three"):
        choose_five(a[:2], b)
    with pytest.raises(ValueError, match="symmetric"):
        choose_five(a, b[1:])
    b[0, 1] = 4
    with pytest.raises(ValueError, match="symmetric"):
        choose_five(a, b)
    a[0, 1] = np.nan
    with pytest.raises(ValueError, match="finite"):
        choose_five(a, b)
