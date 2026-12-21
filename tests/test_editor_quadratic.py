"""Cross-check dual predictions against a direct least-squares fit."""

import numpy as np
import pytest

from evals.selection import quadratic as k
from evals.selection.context_replay import Iteration


def test_normalized_within_one_trip_and_constant_block():
    x = np.array([[0, -1, 4], [2, 1, 4], [4, 0, 4]], "f")
    directions = k.directions(x, (2, 1))
    other = k.directions(x * 23 + 5, (2, 1))
    np.testing.assert_allclose(directions[0], other[0], atol=1e-6)
    assert not directions[1].any()
    assert not directions[0][1, 0]
    gram = k.kernel(directions, directions)
    np.testing.assert_allclose(gram.diagonal(), 0.5, atol=np.finfo(np.float32).eps)
    assert np.min(np.linalg.eigvalsh(gram)) >= -1e-6


def test_kernel_uses_products_only_within_the_same_view():
    left = (np.array([[1.0], [1.0]]), np.array([[1.0], [-1.0]]))
    np.testing.assert_array_equal(k.kernel(left, left), np.ones((2, 2)))


def test_dual_with_free_intercepts_matches_explicit_outer_products():
    rng = np.random.default_rng(746)
    raw = rng.standard_normal((4, 7, 5))
    views = [k.directions(trip, (3, 2)) for trip in raw]
    fields = tuple(np.vstack(c) for c in zip(*views, strict=True))
    explicit = np.column_stack(
        [np.einsum("ni,nj->nij", x, x).reshape(28, -1) for x in fields]
    ).astype(float) / np.sqrt(2)
    gram = k.kernel(fields, fields)
    np.testing.assert_allclose(gram, explicit @ explicit.T, atol=2e-7)
    train = np.array([False, True, False, True])
    y = np.zeros((4, 7))
    y[1, [1, 3]] = 1
    y[3, [0, 6]] = 1
    # Deliberately give the excluded trips no usable answers.
    y[~train] = np.nan
    p = rng.uniform(0.13, 0.39, y.shape)
    p *= 2 / p.sum(axis=1, keepdims=True)
    root, rhs = k.equations(p, y, train)
    assert not rhs[~train].any() and not root[~train].any()
    projected = k.project(rhs, root)
    np.testing.assert_allclose(projected, rhs, atol=1e-14)
    np.testing.assert_allclose((projected * root).sum(1), 0.0, atol=1e-14)
    lam = 0.15
    state = Iteration.start(rhs.reshape(-1, 1))
    for _ in range(20):
        if np.linalg.norm(state.residual) < 1e-7:
            break
        direction = state.direction.reshape(root.shape)
        alpha = k.coefficients(direction, root)
        value = (gram @ alpha.ravel()).reshape(root.shape)
        state.step(k.operator(direction, value, root, lam).reshape(-1, 1))
    assert np.linalg.norm(state.residual) < 1e-7
    coef = k.coefficients(state.beta.reshape(root.shape), root)
    assert not coef[~train].any()
    direct = explicit.reshape(4, 7, -1)[train].reshape(14, -1)
    # Fit a separate unpenalized dummy column for each training trip.
    design = np.column_stack([direct, np.repeat(np.eye(2), 7, axis=0)])
    w = (p[train] * (1 - p[train])).ravel()
    loss = np.diag([lam] * explicit.shape[1] + [0.0, 0.0])
    fit = np.linalg.solve(
        design.T @ (design * w[:, None]) + loss,
        design.T @ (y - p)[train].ravel(),
    )
    np.testing.assert_allclose(gram @ coef.ravel(), explicit @ fit[:-2], atol=3e-6)


def test_input_errors():
    with pytest.raises(ValueError):
        k.directions(np.ones((4, 3)), (4,))
    with pytest.raises(ValueError):
        k.kernel((), ())
    with pytest.raises(ValueError):
        k.project(np.ones((2, 3)), np.ones((2, 4)))
    with pytest.raises(ValueError):
        k.equations(np.full((4, 3), 0.5), np.ones((4, 3)), np.ones(4, dtype=bool))
