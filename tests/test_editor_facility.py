import itertools

import numpy as np
import pytest

from evals.selection.facility import increments, measures, opening


def inputs(n, seed):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 64))
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    quality = rng.normal(size=n)
    penalty = rng.uniform(size=(n, n))
    penalty = (penalty + penalty.T) / 2
    if n > 5:
        penalty[0, 1] = penalty[1, 0] = np.inf
    return quality, penalty, x @ x.T


@pytest.mark.parametrize("size", [5, 6, 9, 12])
def test_opening_matches_every_set_and_cost_directly(size):
    for seed in (1, 4, 17):
        q, p, c = inputs(size, seed)
        choices = opening(q, p, c)
        sets = list(itertools.combinations(range(size), 5))
        sim = np.exp((np.minimum(c, 1) - 1) / 0.13)
        np.fill_diagonal(sim, 1)
        v = np.ones(size)
        criteria = [v, v / sim.sum(1), np.exp(np.clip(q, -2, 2)) / sim.sum(1)]

        def direct(group):
            value = sum(q[i] for i in group) - sum(
                p[i, j] for i, j in itertools.combinations(group, 2)
            )
            cover = [max(sim[i, j] for j in group) for i in range(size)]
            return [value] + [
                value + scale * sum(cover * w) / w.mean()
                for w in criteria
                for scale in (0.05, 0.2)
            ]

        expected = np.argmax([direct(g) for g in sets], axis=0)
        np.testing.assert_array_equal(choices, np.array(sets)[expected])


def test_increment_matches_new_sets_and_reselecting_gains_nothing():
    q, _, c = inputs(100, 8)
    sim, weights = measures(c, q)
    np.testing.assert_allclose(weights.sum(0), 100)
    held = list(range(15))
    prev = sim[held].max(0)
    extra = increments(sim, prev, weights)
    for j in range(len(q)):
        total = sim[held + [j]].max(0) @ weights
        np.testing.assert_allclose(extra[j], total - prev @ weights, atol=2e-13)
    np.testing.assert_array_equal(extra[:15], 0)


def test_ties_and_forbidden_photos():
    q, p, c = inputs(12, 21)
    p.fill(0)
    expected = np.tile(np.arange(5), (7, 1))
    np.testing.assert_array_equal(opening(q * 0, p, c * 0 + 1), expected)
    with pytest.raises(ValueError):
        opening(q, np.full_like(p, np.inf), c)
    with pytest.raises(ValueError):
        opening(q[:4], p[:4, :4], c[:4, :4])
    with pytest.raises(ValueError):
        measures(c, q[:-1])
    c[0, 1] = np.nan
    with pytest.raises(ValueError):
        measures(c, q)
