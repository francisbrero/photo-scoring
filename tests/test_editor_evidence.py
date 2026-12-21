import numpy as np
import pytest

from evals.selection.evidence import NAMES, normalized, representations, summarize
from evals.selection.rivals import combine


def sample():
    rng = np.random.default_rng(411)
    first, second = (rng.permutation(12).reshape(4, 3) for _ in range(2))
    order = np.stack([first, first[:, ::-1], second, second[:, ::-1]])
    return order, rng.normal(size=(*order.shape, 2, 2, 2, 5))


def test_track_each_picture_through_both_changes():
    order, scores = sample()
    e = summarize(order, scores)
    np.testing.assert_array_equal(e.mean, combine(order, scores))
    for k in range(12):
        values = []
        for i, view in enumerate(order):
            row, col = np.argwhere(view == k)[0]
            values.append(scores[i, row, col] - scores[i, :, col].mean(axis=0))
        a, b, c, d = values
        np.testing.assert_allclose(e.mean[k], (a + b + c + d) / 4, atol=1e-14)
        np.testing.assert_allclose(e.opponents[k], abs(a + b - c - d) / 2, atol=1e-14)
        np.testing.assert_allclose(
            e.direction[k], (abs(a - b) + abs(c - d)) / 2, atol=1e-14
        )


def test_bias_and_reversing_presentations_do_not_change_measurements():
    order, scores = sample()
    base = summarize(order, scores)
    bias = np.arange(12).reshape(4, 1, 3, 1, 1, 1, 1)
    for indices in ([1, 0, 3, 2], [2, 3, 0, 1], [3, 2, 0, 1]):
        changed = summarize(order[indices], scores[indices] + bias)
        for k in ("mean", "direction", "opponents"):
            np.testing.assert_allclose(
                getattr(base, k), getattr(changed, k), atol=1e-14
            )


def test_representations_and_question_contrast():
    order, scores = sample()
    x = summarize(order, scores)
    by_name = dict(representations(x))
    assert tuple(by_name) == NAMES
    widths = [10, 10, 10, 10, 40, 20, 20, 40, 40, 120]
    for v, p in zip(by_name.values(), widths, strict=True):
        assert v.shape == (12, p)
        np.testing.assert_allclose(v.mean(axis=0), 0, atol=1e-14)
        np.testing.assert_allclose(np.sum(v * v) / 12, 1)
    for i, name in enumerate(("all", "opponents", "direction")):
        np.testing.assert_allclose(
            by_name["joint"][:, 40 * i : 40 * i + 40], by_name[name] / np.sqrt(3)
        )
    scores[..., 1, :] = scores[..., 0, :]
    same = dict(representations(summarize(order, scores)))
    np.testing.assert_array_equal(same["contrast"], 0)
    np.testing.assert_allclose(
        same["common"], normalized(summarize(order, scores).mean[..., 0, :])
    )


def test_clips_before_recentering_and_respects_small_and_constant_inputs():
    col = np.r_[np.zeros(99), 1e4]
    x = np.column_stack([col, col * 1e-12, col * 0 + 2.5])
    before = x.copy()
    z = normalized(x)
    np.testing.assert_array_equal(x, before)
    np.testing.assert_array_equal(z[:, 2], 0.0)
    assert np.abs(z[:, 1]).max() < 0.01
    y = x - x.mean(0)
    u = np.clip(y / np.maximum(np.std(x, axis=0), 1e-5), -5, 5)
    u -= u.mean(0)
    np.testing.assert_allclose(z, u * 10 / np.linalg.norm(u), atol=1e-12)
    np.testing.assert_array_equal(normalized(np.zeros_like(x)), 0)


def test_disallow_changed_opponents_or_bad_dimensions():
    order, x = sample()
    with pytest.raises(ValueError):
        summarize(order[:2], x[:2])
    with pytest.raises(ValueError):
        summarize(order, x[..., 0])
    with pytest.raises(ValueError):
        summarize(order, x[:, :, :, :1])
    order[1, 0] = order[1, 0, ::-1]
    with pytest.raises(ValueError):
        summarize(order, x)
    with pytest.raises(ValueError):
        normalized(np.full((3, 4), np.inf))
