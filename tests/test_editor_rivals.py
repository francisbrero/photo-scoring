import numpy as np
import pytest

from evals.selection.rivals import combine, evidence, ridge


def test_output_along_sum_is_signed_and_can_be_zero() -> None:
    w = np.array([[[1], [1]], [[0], [1]]])
    values = np.array([[[2]], [[-1]]])
    a, b = evidence(w, values)
    np.testing.assert_allclose(np.exp(a), [[0.5, 0.5], [1e-8, 1]])
    np.testing.assert_allclose(b, [[2, -1], [0, 1]])
    np.testing.assert_array_equal(evidence(w[:1], np.array([[[-1]], [[1]]]))[1], 0)


def test_values_can_be_projected_before_the_image_sums() -> None:
    rng = np.random.default_rng(77)
    w = rng.uniform(size=(3, 2, 7, 10, 20))
    v = rng.normal(size=(3, 2, 10, 20, 16))
    shares, projection = evidence(w, v)
    p = w / w.sum(axis=(-2, -1), keepdims=True)
    total = np.einsum("...qit,...itc->...qc", p, v)
    dot = np.einsum("...qc,...itc->...qit", total, v)
    result = (p * dot).sum(axis=-1) / np.square(total).sum(axis=-1, keepdims=True)
    np.testing.assert_allclose(projection, result, atol=1e-13)
    np.testing.assert_allclose(projection.sum(axis=-1), 1)
    np.testing.assert_allclose(np.exp(shares).sum(axis=-1), 1)
    other = evidence(w[..., ::-1, :] * 5, v[..., ::-1, :, :])
    for x, y in zip((shares, projection), other, strict=True):
        np.testing.assert_allclose(x[..., ::-1], y, atol=1e-13)


@pytest.mark.parametrize("bad", [0, -1, np.nan, np.inf])
def test_bad_attention(bad: float) -> None:
    with pytest.raises(ValueError):
        evidence(np.full((1, 2, 1), bad), np.ones((2, 1, 1)))


def test_correct_position_within_each_presentation() -> None:
    rng = np.random.default_rng(13)
    layout = np.stack([rng.permutation(12).reshape(4, 3) for _ in range(2)])
    layout = np.concatenate([layout, layout[:, :, ::-1]])
    x = rng.normal(size=(12, 2, 5))
    biased = x[layout] + rng.normal(size=(4, 1, 3, 2, 5))
    np.testing.assert_allclose(combine(layout, x[layout], adjust=False), x)
    np.testing.assert_allclose(
        combine(layout, biased), combine(layout, x[layout]), atol=1e-13
    )
    y = np.zeros_like(x)
    for i, groups in enumerate(layout):
        for j in range(3):
            y[groups[:, j]] += (biased[i, :, j] - biased[i, :, j].mean(axis=0)) / len(
                layout
            )
    np.testing.assert_allclose(combine(layout, biased), y, atol=1e-13)
    np.testing.assert_allclose(combine(layout, biased[..., 0, 0]), y[:, 0, 0])
    layout[0, 0, 0] = layout[0, 0, 1]
    with pytest.raises(ValueError):
        combine(layout, biased)


@pytest.mark.parametrize("n,p", [(5, 20), (11, 11), (30, 5)])
def test_ridge_uses_training_scale_and_matches_augmented_least_squares(
    n: int, p: int
) -> None:
    rng = np.random.default_rng(959)
    train = rng.normal(size=(n, p))
    train[:, 0] = 0
    y = rng.integers(3, size=n) / 2
    query = rng.normal(size=(4, p))
    query[0, 1] = 1e6
    scale = np.linalg.norm(train, axis=0) / np.sqrt(n)
    scale[0] = 1e-5
    x = np.concatenate([(train / scale).clip(-5, 5), np.sqrt(p) * np.eye(p)])
    beta = np.linalg.lstsq(x, np.r_[y - 0.1, np.zeros(p)], rcond=None)[0]
    original = [a.copy() for a in (train, y, query)]
    prediction = ridge(train, y, query)
    for before, after in zip(original, (train, y, query), strict=True):
        np.testing.assert_array_equal(before, after)
    np.testing.assert_allclose(
        prediction, (query / scale).clip(-5, 5) @ beta, atol=1e-13
    )
    np.testing.assert_allclose(prediction[1:], ridge(train, y, query[1:]), atol=1e-13)
    with pytest.raises(ValueError):
        ridge(train, y[:-1], query)
