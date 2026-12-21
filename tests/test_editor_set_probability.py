import itertools

import numpy as np
import pytest

from evals.selection import set_probability as sets


def all_edits(matrix, k):
    n = len(matrix)
    groups = np.array(list(itertools.combinations(range(n), k)))
    mass = np.linalg.det(matrix[groups[:, :, None], groups[:, None, :]])
    members = np.eye(n, dtype=int)[groups].sum(1)
    return mass.sum(), mass / mass.sum(), members


def sample(n, seed):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=(n, 4))
    return v @ v.T + np.diag(rng.uniform(0.25, 2, size=n))


@pytest.mark.parametrize("k", [2, 3, 4, 5, 6])
@pytest.mark.parametrize("kind", ["dense", "diagonal", "repeated"])
def test_all_edits_and_replacements(k, kind):
    n = 10
    mat = sample(n, k)
    if kind == "diagonal":
        mat = np.diag(np.diag(mat))
    if kind == "repeated":
        mat = 2 * np.eye(n) + np.ones((n, n))
    law = sets.distribution(mat, k)
    z, p, chosen = all_edits(mat, k)
    assert law.normalizer == pytest.approx(z)
    np.testing.assert_allclose(law.inclusion, p @ chosen, rtol=0.0, atol=2.0e-12)
    assert law.inclusion.sum() == pytest.approx(k)
    review = np.array([7, 3, 0, 9, 6, 4, 5])
    fixed = np.array([7, 6])
    saved = review.copy()

    def exact(ids):
        return p[chosen[:, ids].sum(1) >= k - 1].sum()

    assert sets.chance(law, review) == pytest.approx(exact(review), abs=2.0e-12)
    a, b, d = sets.exchanges(law, review, fixed)
    for i, old in enumerate(a):
        for j, new in enumerate(b):
            alt = np.where(review == old, new, review)
            assert d[i, j] == pytest.approx(exact(alt) - exact(review), abs=2.0e-12)
    best, moves = sets.improve(law, review, fixed)
    np.testing.assert_equal(saved, review)
    assert set(fixed) <= set(best)
    if kind == "repeated":
        assert not moves
    assert exact(best) - exact(review) == pytest.approx(
        sum(u[2] for u in moves), abs=2.0e-12
    )
    assert sets.exchanges(law, best, fixed)[2].max() < 1.0e-10


def test_duplicate_appears_in_both_observed_edits_and_gradient():
    rng = np.random.default_rng(42)
    n = 9
    scores = rng.normal(size=(3, n))
    v = np.stack([sample(n, j) for j in range(3)])
    scale = np.sqrt(np.diagonal(v, axis1=-2, axis2=-1))
    v = v / scale[:, :, None] / scale[:, None, :]
    bases = np.stack([np.broadcast_to(np.eye(n), v.shape), v, v * v], 1)
    edits = np.array(
        [[[0, 1, 7], [7, 1, 0]], [[1, 4, 6], [1, 4, 3]], [[0, 1, 2], [4, 5, 6]]]
    )
    p = np.array([1.7, -0.3, 1.1])
    val, grad = sets.likelihood(p, scores, bases, edits)
    s, c = sets.mixture(bases, p)
    assert c.sum() == pytest.approx(1.0)
    for a in range(3):
        q = np.exp(0.5 * p[0] * scores[a])
        z, _, _ = all_edits(s[a] * q[:, None] * q[None, :], 3)
        loss = 0.0
        for idx in edits[a]:
            sub = s[a][np.ix_(idx, idx)]
            weight = np.linalg.det(sub) * q[idx].prod() ** 2
            loss += np.log(z / weight)
        assert val[a] == pytest.approx(loss, abs=1.0e-11)
    for j, dx in enumerate(np.eye(3) * 0.00001):
        lo = sets.likelihood(p - dx, scores, bases, edits)[0]
        hi = sets.likelihood(p + dx, scores, bases, edits)[0]
        np.testing.assert_allclose(
            grad[:, j], (hi - lo) / 0.00002, atol=4.0e-9, rtol=0.0
        )
    for a, b in zip(
        (val, grad), sets.likelihood(p, scores + 100, bases, edits), strict=True
    ):
        np.testing.assert_allclose(a, b, rtol=0.0, atol=1.0e-11)


def test_ties_and_locked_positions():
    law = sets.distribution(np.diag([1.0, 1.0, 1.0, 4.0, 4.0, 1.0]), 3)
    r, m = sets.improve(law, np.array([2, 1, 0]), np.array([2]), 1)
    assert m[0][:2] == (0, 3)
    np.testing.assert_array_equal(r, [1, 2, 3])
    assert sets.chance(law, np.arange(6)) == 1.0
    assert sets.exchanges(law, r, r)[2].shape == (0, 3)
    r, m = sets.improve(law, np.arange(6), np.array([], dtype=int))
    assert m == []


def test_singular_similarities_and_invalid_inputs():
    v = np.ones((4, 4))
    law = sets.distribution(np.eye(4), 2)
    for m in [
        np.eye(4)[:3],
        np.eye(4) * np.nan,
        -np.eye(5),
        np.triu(v),
        np.zeros((3, 3)),
    ]:
        with pytest.raises(ValueError):
            sets.distribution(m, 2)
    with pytest.raises(ValueError):
        sets.distribution(v, 0)
    for a in [[1, 1], [1, 4], [0], [1.0, 2.0]]:
        with pytest.raises(ValueError):
            sets.chance(law, np.array(a))
    with pytest.raises(ValueError):
        sets.exchanges(law, np.arange(3), np.array([3]))
    with pytest.raises(ValueError):
        sets.likelihood(
            np.ones(1),
            np.ones((1, 4)),
            np.eye(4)[None, None],
            np.array([[[1, 2], [2, 2]]]),
        )
    # The fixed identity term preserves support for identical subject vectors.
    s, _ = sets.mixture(np.stack([np.eye(4), v], 0)[None], np.array([1.0, 12.0]))
    assert np.min(np.linalg.eigvalsh(s)) >= 0.001 - 1.0e-12


def test_nine_of_ten_by_conditioning_on_each_outside_photo():
    matrix = sample(100, 27)
    law = sets.distribution(matrix, 10)
    take = np.arange(0, 90, 3)
    inside = matrix[np.ix_(take, take)]
    others = np.setdiff1d(np.arange(100), take)
    weights = matrix[others, others]
    cross = matrix[np.ix_(others, take)]
    # For each possible outside choice remove its direction from the inside
    # block. The coefficient of x^9 in det(I + x * block) counts the rest.
    blocks = inside - cross[:, :, None] * cross[:, None, :] / weights[:, None, None]

    def coefficient(mat, degree):
        roots = np.linalg.eigvalsh(mat)
        poly = np.array([1.0])
        for r in roots:
            poly = np.convolve(poly, [1.0, r])[: degree + 1]
        return poly[degree]

    nine = weights @ np.array([coefficient(x, 9) for x in blocks])
    prob = (coefficient(inside, 10) + nine) / coefficient(matrix, 10)
    assert sets.chance(law, take) == pytest.approx(prob, rel=1.0e-10, abs=0.0)
    a, b, d = sets.exchanges(law, take, take[:15])
    for i, j in [(0, 0), (5, 47), (14, 69)]:
        other = sets.chance(law, np.where(take == a[i], b[j], take))
        assert other == pytest.approx(prob + d[i, j], rel=1.0e-10, abs=0.0)
