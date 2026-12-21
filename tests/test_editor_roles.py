from itertools import combinations
from math import comb

import numpy as np
import pytest

from evals.selection import roles


def enumerate_sets(q, h, a, b):
    total = 0.0
    p, r = np.zeros((2, len(q)))
    for left in combinations(range(len(q)), a):
        for right in combinations(sorted(set(range(len(q))) - set(left)), b):
            weight = np.exp(
                sum(q[i] + h[i] for i in left) + sum(q[i] - h[i] for i in right)
            )
            total += weight
            p[list(left)] += weight
            r[list(right)] += weight
    return np.log(total), p / total, r / total


@pytest.mark.parametrize("a,b", [(2, 1), (0, 3), (3, 0), (3, 3), (3, 4)])
def test_agrees_with_every_small_assignment(a, b):
    rng = np.random.default_rng(374)
    q, h = rng.normal(size=(2, 3, 7))
    z, p, r = roles.distribution(q, h, a, b)
    for i in range(len(q)):
        expected = enumerate_sets(q[i], h[i], a, b)
        np.testing.assert_allclose(z[i], expected[0], atol=1e-12)
        np.testing.assert_allclose(p[i], expected[1], atol=1e-12)
        np.testing.assert_allclose(r[i], expected[2], atol=1e-12)
    np.testing.assert_allclose(p.sum(1), a)
    np.testing.assert_allclose(r.sum(1), b)
    assert np.all(p + r <= 1 + 1e-12)
    shifted = roles.distribution(q + 300, h - 400, a, b)
    np.testing.assert_allclose(shifted.log_weight, z - 100 * a + 700 * b)
    np.testing.assert_allclose(shifted.first, p)
    np.testing.assert_allclose(shifted.second, r)


def test_likelihood_ignores_order_and_differentiates_both_roles():
    rng = np.random.default_rng(56)
    q, h = rng.normal(size=(2, 2, 7))
    edits = np.array([[[0, 3, 5], [2, 4, 0]], [[1, 4, 5], [2, 6, 0]]])
    value, dq, dh = roles.loss(q, h, edits, 1, 2)
    same = roles.loss(q, h, edits[:, ::-1, ::-1], 1, 2)
    swapped = roles.loss(q, -h, edits, 2, 1)
    for x, y, z in zip(
        (value, dq, dh), same, (swapped[0], swapped[1], -swapped[2]), strict=True
    ):
        np.testing.assert_allclose(x, y, atol=1e-12)
        np.testing.assert_allclose(x, z, atol=1e-12)
    for scores, ans in ((q, dq), (h, dh)):
        for idx in np.ndindex(scores.shape):
            prev = scores[idx]
            scores[idx] = prev + 1e-5
            above = roles.loss(q, h, edits, 1, 2)[0].sum()
            scores[idx] = prev - 1e-5
            below = roles.loss(q, h, edits, 1, 2)[0].sum()
            scores[idx] = prev
            assert ans[idx] == pytest.approx((above - below) / 2e-5, abs=1e-8)


def test_balanced_edit_and_single_role_agree_when_roles_are_equal():
    q = np.zeros((1, 100))
    edits = np.arange(10)[None, None]
    for a in [0, 1, 5, 10]:
        val, dq, _ = roles.loss(q, q, edits, a, 10 - a)
        np.testing.assert_allclose(val, np.log(float(comb(100, 10))))
        np.testing.assert_allclose(dq[:, :10], -0.9)
        np.testing.assert_allclose(dq[:, 10:], 0.1)


def test_invalid_quotas_and_repeated_choices():
    q = np.zeros((1, 3))
    with pytest.raises(ValueError):
        roles.distribution(q, q, 3, 1)
    with pytest.raises(ValueError):
        roles.loss(q, q, np.array([[[0, 0]]]), 1, 1)
