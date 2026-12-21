import numpy as np
import pytest

from evals.selection import stability as exp


@pytest.mark.parametrize("image,retained", [(True, 29), (False, 40)])
def test_masks_balance_each_feature_in_both_blocks(image, retained):
    masks = exp.masks(0, 89, image=image)
    assert masks.shape == (100, 89)
    assert masks.dtype == np.float32
    np.testing.assert_array_equal(masks, exp.masks(0, 89, image=image))
    assert not np.array_equal(masks[:50], masks[50:])
    assert not np.array_equal(masks, exp.masks(1, 89, image=image))
    assert not np.array_equal(masks[:, 0], masks[:, 1])
    for part in np.split(masks, 2):
        np.testing.assert_array_equal(np.count_nonzero(part, axis=0), retained)
        np.testing.assert_allclose(part.astype(float).mean(0), 1.0, atol=5.0e-8)
    for fit, width in [(3, 5), (-1, 5), (1, 0)]:
        with pytest.raises(ValueError):
            exp.masks(fit, width, image=image)


def test_normalization_and_equal_weighting_of_fits():
    x = np.random.default_rng(16).normal(size=(3, 14, 9, 3))
    obs = exp.forecasts(x)
    assert obs.shape == (14, 2, 9)
    rng = np.random.default_rng(86)
    a = rng.uniform(0.01, 7, (3, 14, 1, 3))
    np.testing.assert_allclose(exp.forecasts(x * a + 5.0), obs, atol=1.0e-12)
    np.testing.assert_allclose(
        exp.forecasts(x[::-1, ::-1, ::-1]), obs[::-1, :, ::-1], atol=1.0e-12
    )
    for i in range(14):
        vote = np.mean([(r - r.mean(0)) / r.std(0) for r in x[:, i]], axis=0)
        for j, y in enumerate([vote[:, 0], vote.mean(1)]):
            np.testing.assert_allclose(
                (y - y.mean()) / y.std(), obs[i, j], atol=1.0e-12
            )
    with pytest.raises(ValueError):
        exp.forecasts(x[0])
    with pytest.raises(ValueError):
        exp.forecasts(x * np.nan)


def test_readouts_use_per_photo_deviation_and_average_tied_rank():
    x = np.array([[[1, 8, 1, 5], [2, 2, 5, 8]], [[2, 1, 3, 6], [9, 9, 6, 9]]], float)
    v = exp.readouts(x)
    assert set(v) == {"mean", "lower", "upper", "rank"}

    def check(key, a):
        y = (a - a.mean(1, keepdims=True)) / a.std(1, keepdims=True)
        np.testing.assert_allclose(v[key], y, atol=1.0e-12)

    check("mean", x.mean(0))
    check("lower", x.min(0))
    check("upper", x.max(0))
    check(
        "rank",
        np.array([[1.5 + 2, 4 + 1, 1.5 + 3, 3 + 4], [1.5 + 3, 1.5 + 3, 3 + 1, 4 + 3]]),
    )
    for k, item in exp.readouts(x[::-1, :, ::-1]).items():
        np.testing.assert_allclose(item, v[k][:, ::-1], atol=1.0e-12)
    with pytest.raises(ValueError):
        exp.readouts(x[0])
    with pytest.raises(ValueError):
        exp.readouts(x * np.inf)


def test_no_discrimination_when_every_photo_has_the_same_scores():
    x = np.broadcast_to(np.arange(300).reshape(1, 100, 1, 3), (3, 100, 5, 3))
    values = exp.forecasts(x)
    for y in exp.readouts(values).values():
        np.testing.assert_array_equal(y, 0.0)
