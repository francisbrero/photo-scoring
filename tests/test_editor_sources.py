import numpy as np
import pytest

from evals.selection.sources import combine, correlations, estimates, standardize


def test_questions_use_the_declared_columns() -> None:
    rng = np.random.default_rng(42)
    a = rng.normal(size=(2, 100, 5))
    values = estimates(a)
    for i, affected in enumerate(([0], [0, 1], [1], [0, 1], [])):
        b = a.copy()
        b[0, :, i] = -b[0, :, i]
        other = estimates(b)
        for k in range(2):
            assert (k in affected) == bool(np.any(other[0, :, k] != values[0, :, k]))
        np.testing.assert_array_equal(other[1], values[1])
    shifted = a * np.arange(1, 6) + np.arange(5)
    np.testing.assert_allclose(estimates(shifted), values, atol=1.0e-12)


def test_weights_reduce_the_influence_of_a_duplicate() -> None:
    x = np.array([[-1, -1, 1], [1, 1, -1], [1, 1, 1], [-1, -1, -1]], dtype=float)
    c, w = correlations(x[None])
    np.testing.assert_allclose(c[0], np.corrcoef(x.T))
    np.testing.assert_allclose(w[0], [3 / 11, 3 / 11, 5 / 11])


def test_combination_is_unchanged_by_source_or_photo_order() -> None:
    rng = np.random.default_rng(61)
    x = standardize(rng.integers(0, 5, (4, 100, 8)).astype(float))
    x[:, :, 0] = 0
    orig = combine(x)
    assert len(orig) == 8
    test = combine(x[::-1, ::-1, ::-1])
    first = combine(x[:1])
    for key, v in orig.items():
        np.testing.assert_allclose(test[key][::-1, ::-1], v, atol=1.0e-12)
        np.testing.assert_allclose(first[key], v[:1], atol=1.0e-12)
    z = np.stack(
        [
            ((x < row).sum(axis=1) + 0.5 * (1 + (x == row).sum(axis=1)))
            for row in x.transpose(1, 0, 2)[:, :, None, :]
        ],
        axis=1,
    )
    np.testing.assert_allclose(orig["ranks"], standardize(z.mean(axis=2)), atol=1.0e-12)


def test_standardized_extremes_and_disagreement() -> None:
    rng = np.random.default_rng(353)
    x = standardize(rng.random((3, 100, 8)))
    v = combine(x)
    np.testing.assert_allclose(
        v["median"], standardize(np.median(x, axis=2)), atol=1.0e-12
    )
    np.testing.assert_allclose(
        v["low"], standardize(np.partition(x, 1, axis=2)[:, :, 1])
    )
    np.testing.assert_allclose(
        v["high"], standardize(np.partition(x, 6, axis=2)[:, :, 6])
    )
    np.testing.assert_allclose(
        v["plus"],
        standardize(x.mean(2) + np.sqrt((x * x).mean(2) - x.mean(2) ** 2)),
        atol=1.0e-12,
    )
    with pytest.raises(ValueError):
        combine(x[:, :, :7])
    with pytest.raises(ValueError):
        estimates(x)
    x[0, 0, 1] = np.nan
    with pytest.raises(ValueError):
        combine(x)


def test_constant_signals_are_neutral() -> None:
    x = np.zeros((2, 1, 8))
    _, w = correlations(x)
    np.testing.assert_allclose(w, 1 / 8)
    for value in combine(x).values():
        np.testing.assert_array_equal(value, 0)
