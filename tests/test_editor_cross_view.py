"""Independent, small checks of prediction from the other photographs."""

import numpy as np
import pytest

from evals.selection import cross_view as cv


@pytest.mark.parametrize("size", [2, 8, 24])
@pytest.mark.parametrize("penalty", [0.25, 4.0])
def test_fit_without_each_row_matches_joint_inverse(size, penalty):
    rng = np.random.default_rng(size)
    x = rng.normal(size=(size, 12)) + 4
    y = rng.normal(size=(size, 3))
    weights = cv.leave_one_out(x @ x.T, penalty)
    np.testing.assert_array_equal(weights.diagonal(), np.zeros(size))
    np.testing.assert_allclose(weights.sum(1), 1)
    for i, row in enumerate(weights):
        other = np.arange(size) != i
        features = np.column_stack([np.ones(size), x])
        samples = features[other]
        gram = samples.T @ samples + np.diag([0] + [penalty] * x.shape[1])
        direct = np.linalg.solve(gram, samples.T @ y[other])
        np.testing.assert_allclose(row @ y, features[i] @ direct, atol=1e-10)
        before = row @ y
        y[i] += 100
        np.testing.assert_equal(before, row @ y)


def test_geometry_and_scores_follow_a_reordered_album():
    rng = np.random.default_rng(42)
    x = rng.normal(size=(10, 18, 12))
    matrix = x @ x.transpose(0, 2, 1)
    y = rng.normal(size=(18, 8))
    order = rng.permutation(18)
    w, a = cv.geometry(matrix)
    permuted, b = cv.geometry(matrix[:, order][:, :, order])
    np.testing.assert_allclose(w[:, order][:, :, order], permuted, atol=1e-10)
    np.testing.assert_allclose(a[order], b, atol=1e-10)
    np.testing.assert_allclose(
        cv.differences(w, y)[order],
        cv.differences(permuted, 3 * y[order] + 8),
        atol=1e-10,
    )
    assert a.shape == (18, 72) and cv.differences(w, y).shape == (18, 48)


def test_error_and_direction_are_the_direct_feature_comparisons():
    rng = np.random.default_rng(310)
    x = rng.normal(size=(10, 21, 7))
    w, fields = cv.geometry(x @ x.transpose(0, 2, 1))
    for j in range(len(x)):
        v = x[j] - x[j].mean(0)
        v /= np.sqrt((v**2).sum() / len(v))
        err = v - w[0] @ v
        for start, direct in [
            (4, np.log1p((err**2).sum(1))),
            (14, (err * v).sum(1)),
        ]:
            expected = (direct - direct.mean()) / direct.std()
            np.testing.assert_allclose(
                fields[:, start + j], expected.clip(-4, 4), atol=1e-9
            )


def test_constants_and_rounded_gram_matrices():
    x = np.ones((10, 8, 8))
    w, values = cv.geometry(x)
    np.testing.assert_allclose(w, np.tile((1 - np.eye(8)) / 7, (3, 1, 1)))
    np.testing.assert_allclose(values, 0, atol=1e-7)
    np.testing.assert_allclose(cv.differences(w, x[0]), 0, atol=1e-7)
    x[:, 2, 3] = x[:, 3, 2] = 0.999
    k = cv.kernels(x.astype(np.float16))
    assert np.linalg.eigvalsh(k).min() > -1e-10
    np.testing.assert_allclose(np.trace(k, axis1=1, axis2=2), 8)
    np.testing.assert_allclose(k.sum(1), 0, atol=1e-9)


def test_intercepts_hit_target_under_large_shifts():
    logits = np.array([[8, 8, 8, 8], [-40, 4, 0, 35], [0, -7, 0, -1.5]])
    shifts = np.array([2000, -1000, 3])[:, None]
    for count in (1, 2, 3):
        fixed = logits + cv.intercepts(logits, count)
        p = 1 / (1 + np.exp(-fixed))
        np.testing.assert_allclose(p.sum(1), count, atol=1e-9)
        np.testing.assert_allclose(
            logits + shifts + cv.intercepts(logits + shifts, count), fixed, atol=1e-9
        )


def test_profiled_gradient_against_differences():
    rng = np.random.default_rng(55)
    x = rng.normal(size=(6, 14, 8))
    theta = rng.normal(size=8)
    y = np.stack([rng.permutation([1, 1, 0.5, 0.5] + [0] * 10) for _ in range(6)])
    offsets = rng.normal(size=y.shape)

    def loss(b):
        return cv.objective(b, x, y, offsets, 4.2, count=3)

    eps = 1e-5
    numeric = [
        (loss(theta + d)[0] - loss(theta - d)[0]) / (2 * eps)
        for d in eps * np.eye(len(theta))
    ]
    np.testing.assert_allclose(loss(theta)[1], numeric, rtol=2e-6, atol=1e-6)


@pytest.mark.parametrize("invalid", [0, -1, np.inf, np.nan])
def test_reject_invalid_regularization(invalid):
    with pytest.raises(ValueError):
        cv.leave_one_out(np.eye(7), invalid)


def test_partial_or_misaligned_inputs_cannot_supply_a_vote():
    with pytest.raises(ValueError):
        cv.geometry(np.ones((10, 6, 3)))
    with pytest.raises(ValueError):
        cv.leave_one_out(np.eye(1))
    with pytest.raises(ValueError):
        cv.differences(np.zeros((3, 3, 3)), np.ones((3, 2)))
    with pytest.raises(ValueError):
        cv.differences(np.tile(np.eye(3), (3, 1, 1)), np.ones((3, 2)))
    with pytest.raises(ValueError):
        cv.intercepts(np.zeros((3, 2)), 2)
    with pytest.raises(ValueError):
        cv.objective(
            np.ones(2), np.ones((2, 12, 2)), np.zeros((2, 12)), np.zeros((2, 12)), 10
        )
