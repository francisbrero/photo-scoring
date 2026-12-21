"""Safeguards for training on pair decisions without trip or editor leakage."""

import numpy as np
import pytest

from evals.selection import repeat_calibration as calibration


def test_cutoff_checks_stricter_settings_too():
    # 100% in the top 200, 94% in the top 300, 95.5% in all 400.
    score = np.repeat([3.0, 2.0, 1.0], [200, 100, 100])
    target = np.ones(400, dtype=bool)
    target[200:218] = False
    assert calibration.threshold(score, target) == (2.05, 200, 200)


def test_cutoff_counts_ties_and_requires_enough_pairs():
    target = np.arange(200) < 190
    score = np.full(200, 1.0)
    assert calibration.threshold(score, target) == (0.0, 200, 190)
    assert calibration.threshold(score[:-1], target[:-1]) == (None, 0, 0)
    assert calibration.threshold(score, ~target) == (None, 0, 0)


def test_rejects_bad_inputs():
    target = np.arange(200) < 100
    score = np.arange(200, dtype=float)
    with pytest.raises(ValueError):
        calibration.threshold(score, target.astype(int))
    with pytest.raises(ValueError):
        calibration.threshold(score, target[1:])
    score[0] = np.nan
    with pytest.raises(ValueError):
        calibration.threshold(score, target)
    with pytest.raises(ValueError):
        calibration.calibrate(np.ones((200, 1)), target, np.arange(200) % 4)
    with pytest.raises(ValueError):
        calibration.calibrate(np.ones((200, 1)), target, np.arange(200) % 5)
    with pytest.raises(ValueError):
        calibration.calibrate(np.ones((200, 6)) * 1.5, target, np.arange(200) % 5)


def test_binary16_row_order():
    x = np.arange(240, dtype="<f2").reshape(40, 6)
    encoded = x.tobytes().hex()
    np.testing.assert_array_equal(calibration.decode(encoded), x)
    with pytest.raises(ValueError):
        calibration.decode(encoded[:-2])
    with pytest.raises(ValueError):
        calibration.decode(encoded.upper())


def test_calibration_replays_both_reviewers_and_all_folds():
    models = calibration.replay()
    apple = models["apple"]
    travel = models["apple-scenes"]
    assert apple[1:] == (1.6, 4157, 3951)
    assert travel[1:] == (1.55, 4731, 4502)
    np.testing.assert_allclose(
        apple.weights, [-12.69259838, 17.61106847], atol=1e-6, rtol=0
    )
    np.testing.assert_allclose(
        travel.weights,
        [
            -130.09312266,
            1.34318641,
            3.56100120,
            0.56563867,
            116.98254866,
            10.47240415,
            3.23298120,
        ],
        atol=1e-6,
        rtol=0,
    )
