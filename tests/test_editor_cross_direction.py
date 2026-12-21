"""Directional operators and profiled curvature on synthetic measurements."""

import numpy as np
import pytest

from evals.selection import cross_direction as d, cross_view as cv


def trial():
    rng = np.random.default_rng(16)
    raw = rng.normal(size=(17, 12))
    images = rng.normal(size=(10, 17, 5))
    return raw, images @ images.transpose(0, 2, 1)


def test_balance_preserves_each_view_and_constants():
    raw, _ = trial()
    original = raw.copy()
    fields = d.balanced(raw, (2, 4, 6))
    assert np.array_equal(raw, original)
    for x in np.split(fields, [2, 6], axis=1):
        np.testing.assert_allclose(x.mean(0), 0, atol=1e-7)
        np.testing.assert_allclose(np.mean((x * x).sum(1)), 1 / 3, atol=1e-7)
    raw[:, :2] = 0.1
    assert not d.balanced(raw, (2, 10))[:, :2].any()
    with pytest.raises(ValueError):
        d.balanced(raw, (13,))
    with pytest.raises(ValueError):
        d.balanced(raw, (0, 12))


def test_maps_match_full_descriptor_differences():
    raw, k = trial()
    fields = d.balanced(raw, (6, 6))
    maps = d.operators(fields, k)
    k0 = cv.kernels(k)
    output = maps @ fields
    assert output.shape == (7, 17, 12)
    np.testing.assert_array_equal(output[0], fields)
    for j, g in enumerate(cv.GROUPS):
        predicted = cv.leave_one_out(k0[list(g)].mean(0)) @ fields
        diff = fields - predicted
        lengths = np.linalg.norm(diff, axis=1, keepdims=True)
        np.testing.assert_allclose(
            output[1 + 2 * j], diff / np.sqrt((lengths**2).mean()), atol=1e-8
        )
        np.testing.assert_allclose(output[2 + 2 * j], diff / lengths, atol=1e-8)
    permutation = np.random.default_rng(8).permutation(17)
    m = d.operators(fields[permutation], k[:, permutation][:, :, permutation])
    np.testing.assert_allclose(
        m @ fields[permutation], output[:, permutation], atol=1e-8
    )


def test_no_information_when_measurements_are_identical():
    x, k = trial()
    assert not d.operators(np.zeros_like(x), k)[1:].any()
    with pytest.raises(ValueError):
        d.operators(x[1:], k)
    with pytest.raises(ValueError):
        d.operators(x * np.nan, k)


def test_batched_operator_and_transpose_match_dense():
    rng = np.random.default_rng(12)
    operators = rng.normal(size=(5, 7, 17, 17))
    inputs = rng.normal(size=(5, 17, 70))
    gradients = rng.normal(size=inputs.shape)
    p = d.project(operators, inputs)
    q = d.project(operators, gradients, reverse=True)
    for i, j in np.ndindex(5, 7):
        block = np.s_[i, :, 10 * j : 10 * (j + 1)]
        np.testing.assert_allclose(p[block], operators[i, j] @ inputs[block])
        np.testing.assert_allclose(q[block], operators[i, j].T @ gradients[block])
    np.testing.assert_allclose(np.vdot(p, gradients), np.vdot(inputs, q), atol=1e-8)
    with pytest.raises(ValueError):
        d.project(operators, inputs[:, :, :-1])


def test_profiled_curvature_matches_intercepts_by_finite_differences():
    rng = np.random.default_rng(109)
    x = rng.normal(size=(3, 17, 7))
    delta = rng.normal(size=x.shape)

    def probabilities(change):
        logits = (x + change * delta).transpose(0, 2, 1).reshape(-1, 17)
        p = 1 / (1 + np.exp(-logits - cv.intercepts(logits, 5)))
        return p.reshape(3, 7, 17).transpose(0, 2, 1)

    p = probabilities(0)
    w = p * (1 - p)
    h = 1e-4
    np.testing.assert_allclose(
        d.curvature(w, delta),
        (probabilities(h) - probabilities(-h)) / (2 * h),
        atol=3e-8,
    )
    np.testing.assert_allclose(
        d.curvature(w, delta + 4), d.curvature(w, delta), atol=1e-10
    )
    w[0] = 0
    assert not d.curvature(w, delta)[0].any()
    with pytest.raises(ValueError):
        d.curvature(-w, delta)


def test_combined_product_matches_full_weighted_matrices():
    x, k = trial()
    operators = d.operators(x, k)
    rng = np.random.default_rng(3)
    weights = rng.uniform(0, 0.25, (1, 17, 14))
    direction = rng.normal(size=(12, 14))
    z = d.project(operators[None], (x @ direction)[None])
    result = d.project(operators[None], d.curvature(weights, z), reverse=True)[0]
    result = x.T @ result
    for j in range(14):
        values = operators[j // 2] @ x
        w = weights[0, :, j]
        hessian = np.diag(w) - np.outer(w, w) / sum(w)
        np.testing.assert_allclose(
            result[:, j], values.T @ hessian @ values @ direction[:, j]
        )
