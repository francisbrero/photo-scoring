"""Verify the linear terms of the joint opening independently of the album cache."""

import numpy as np
import pytest

pytest.importorskip("scipy")

from scipy.special import expit, logit

from evals.selection import fit_joint, fit_opening


@pytest.fixture
def albums():
    rng = np.random.default_rng(16)
    design = rng.normal(size=(6, 100, 11))
    design[:, :, 3] = 4
    design[:, :, 4] = design[:, :, 5]
    ranks = np.argsort(np.argsort(design[:, :, 2], axis=1), axis=1)
    votes = (ranks >= 95).astype(float)
    ten = (ranks >= 90).astype(float)
    targets = np.stack([votes, ten, (ranks >= 70), np.roll(ten, 1, 1), ten**2], axis=2)
    return design, votes, targets


def test_five_fits_focal_objective(albums):
    x, y, _ = albums
    model = fit_joint.five(x.copy(), y)
    scale = np.maximum(1.0e-7, x.std(axis=(0, 1)))
    _, grad = fit_opening.loss(x @ model, y)
    normalized = (x - x.mean(axis=(0, 1))) / scale
    gradient = normalized.reshape(-1, len(scale)).T @ grad.ravel()
    np.testing.assert_allclose(gradient + 6400 * model * scale, 0, atol=0.005)
    assert model[3] == 0
    assert model[4] == pytest.approx(model[5])
    assert np.argmax(model) == 2


def test_stages_match_three_individual_penalized_gradients(albums):
    x, _, y = albums
    model = fit_joint.stages(x.copy(), y)
    assert model.shape == (11, 3)
    scale = np.maximum(1.0e-5, x.std(axis=(0, 1)))
    x = (x - x.mean(axis=(0, 1))).reshape(-1, len(scale))
    y = y.reshape(-1, 5)[:, [0, 1, 3]]
    logits = x @ model + logit(y.mean(0))
    for _ in range(10):
        p = expit(logits)
        logits -= (p - y).sum(0) / (p * (1 - p)).sum(0)
    gradient = (x / scale).T @ (expit(logits) - y)
    np.testing.assert_allclose(gradient + 1600 * model * scale[:, None], 0, atol=0.012)
    np.testing.assert_array_equal(model[3], 0)
    np.testing.assert_allclose(model[4], model[5])


def test_five_requires_full_albums_and_five_choices(albums):
    x, y, _ = albums
    with pytest.raises(ValueError, match="five votes"):
        fit_joint.five(x, y * 2)
    with pytest.raises(ValueError, match="100-photo"):
        fit_joint.five(x.astype("f"), y)
    with pytest.raises(ValueError, match="100-photo"):
        fit_joint.five(x[:, :50].copy(), np.full((6, 50), 0.1))


def test_invalid_training_inputs_rejected_before_consuming_design(albums):
    x, _, y = albums
    initial = x.copy()
    with pytest.raises(ValueError, match="both selected"):
        fit_joint.stages(x, y * 0)
    with pytest.raises(ValueError, match="five support"):
        fit_joint.stages(x, y[:, :, :4])
    y[0, 0, 1] = 1.01
    with pytest.raises(ValueError, match="valid targets"):
        fit_joint.stages(x, y)
    np.testing.assert_equal(x, initial)
