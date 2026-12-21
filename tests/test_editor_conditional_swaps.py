"""Checks for learning and applying conditional substitutions."""

from itertools import combinations, permutations

import numpy as np
import pytest

from evals.selection import conditional_swaps as swaps


def test_context_excludes_both_contenders():
    order = np.array([3, 5, 1, 2, 4, 0])
    inside, outside, others = swaps.contests(order, 2, 4)
    assert inside.tolist() == [1, 1, 2, 2]
    assert outside.tolist() == [4, 0, 4, 0]
    assert others.tolist() == [[3, 5, 2], [3, 5, 2], [3, 5, 1], [3, 5, 1]]
    with pytest.raises(ValueError):
        swaps.contests(order % 3, 2, 4)


def test_ties_do_not_count_in_either_direction():
    inside = np.array([1, 0])
    outside = np.array([0, 1])
    votes = np.array([[0, 1, 1, 0, 1], [0, 1, 0, 1, 0]], dtype=bool)
    wins, losses = swaps.outcomes(votes, inside, outside)
    assert wins.tolist() == [2, 1]
    assert losses.tolist() == [1, 2]
    with pytest.raises(ValueError):
        swaps.outcomes(votes.astype(int), inside, outside)


def test_forecast_changes_sign_and_uses_same_remaining_substitutes():
    rng = np.random.default_rng(16)
    a, b, same = swaps.contests(rng.permutation(12), 3, 7)
    values = rng.normal(size=(12, 74))
    sim = rng.uniform(0.55, 1, size=(3, 12, 12))
    sim = (sim + sim.transpose(0, 2, 1)) / 2
    x = swaps.contrasts(values, sim, a, b, same)
    assert x.shape == (20, 130)
    np.testing.assert_array_equal(x[:, :74], values[b] - values[a])
    np.testing.assert_array_equal(x, -swaps.contrasts(values, sim, b, a, same))
    w = rng.standard_normal(x.shape[1])
    u, v = values[a, 1], values[b, 1]
    corrected = swaps.expected_gain(u, v, x @ w)
    np.testing.assert_allclose(corrected, -swaps.expected_gain(v, u, -x @ w))
    np.testing.assert_allclose(
        swaps.expected_gain(u, v), swaps.probability(v) - swaps.probability(u)
    )
    # A large diagonal has no influence on any other photo's support.
    i = np.arange(12)
    sim[:, i, i] = 100
    np.testing.assert_array_equal(x, swaps.contrasts(values, sim, a, b, same))


@pytest.mark.parametrize("shape", [(3, 2), (2, 5), (4, 4), (1, 7)])
def test_global_assignment_agrees_with_full_search(shape):
    pytest.importorskip("scipy.optimize")
    rng = np.random.default_rng(45)
    n, m = shape
    for _ in range(10):
        gain = rng.integers(-4, 7, (n, m))
        order = rng.permutation(n + m + 2)
        original = order.copy()
        for limit in range(min(shape) + 1):
            best = max(
                sum(gain[i, j] for i, j in zip(row, col, strict=True))
                for count in range(limit + 1)
                for row in combinations(range(n), count)
                for col in permutations(range(m), count)
            )
            after = swaps.exchange(order, gain, limit)
            np.testing.assert_array_equal(order, original)
            np.testing.assert_array_equal(np.sort(after), np.sort(order))
            np.testing.assert_array_equal(after[:2], order[:2])
            indices = np.argsort(order)[after]
            np.testing.assert_array_equal(indices[indices], np.arange(len(order)))
            left = np.flatnonzero(after[2 : 2 + n] != order[2 : 2 + n])
            right = indices[left + 2] - 2 - n
            assert np.all(right >= 0)
            used = gain[left, right]
            assert len(used) <= limit and np.all(used > 0) and used.sum() == best


def test_reject_invalid_assignment():
    pytest.importorskip("scipy.optimize")
    with pytest.raises(ValueError):
        swaps.exchange(np.arange(4), np.ones((3, 2)), 1)
    with pytest.raises(ValueError):
        swaps.exchange(np.arange(4), np.array([[np.nan]]), 1)
