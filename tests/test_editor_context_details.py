import numpy as np
import pytest
from evals.selection.context_details import album, focus
from evals.selection.regions import compress, restore


def test_more_weight_on_specific_patches():
    # Keep favors the first token of picture one, cut the second.
    x = np.array([[[[1, 0], [1, 1]]], [[[0, 1], [9, 9]]]])
    v = np.array([[[[3, 4], [1, 1]], [[2, 1], [3, 0]]]])
    common, delta = focus(x, v)
    np.testing.assert_array_equal(common, 0)
    np.testing.assert_array_equal(delta, [[2, 3], [0, 0]])
    np.testing.assert_array_equal(focus(x[::-1], v)[1], -delta)


def test_same_questions_repetitions_mass_shift_and_reordering():
    rng = np.random.default_rng(349)
    w = rng.random((3, 2, 4, 10, 20))
    v = rng.normal(size=(3, 4, 10, 20, 6))
    idx = rng.permutation(10)
    a, b = focus(w, v)
    assert a.shape == b.shape == (3, 10, 24)
    altered = w * rng.uniform(0.1, 2, (3, 2, 4, 10, 1))
    u, t = focus(altered[:, :, :, idx], v[:, :, idx] + 2)
    np.testing.assert_allclose(a[:, idx], u, atol=1e-14)
    np.testing.assert_allclose(b[:, idx], t, atol=1e-14)
    np.testing.assert_allclose(focus(np.ones_like(w), v), 0.0, atol=1e-14)
    np.testing.assert_allclose(focus(w, np.ones_like(v)), 0.0, atol=1e-14)
    w[:, 0] = w[:, 1]
    np.testing.assert_array_equal(focus(w, v)[1], 0)
    v[:, :, 1] = v[:, :, 0]
    w[:, :, :, 1] = w[:, :, :, 0]
    z = focus(w, v)[0]
    np.testing.assert_array_equal(z[:, 1], z[:, 0])


def test_picture_and_letter_effects_on_all_layers():
    rng = np.random.default_rng(132)
    a = rng.permutation(8).reshape(4, 2)
    order = np.stack([a, a[:, ::-1], a[::-1], a[::-1, ::-1]])
    raw = rng.normal(size=(8, 4, 4, 128))
    bias = rng.normal(size=(4, 1, 2, 4, 4, 128))
    x = album(order, raw[order] + bias)
    control = np.empty_like(raw)
    for i in range(8):
        v = []
        for j, q in enumerate(order):
            _, col = np.argwhere(q == i)[0]
            v.append(raw[i] - raw[q[:, col]].mean(0))
        avg = np.mean(v, axis=0)
        control[i] = avg / np.linalg.norm(avg, axis=-1, keepdims=True)
    np.testing.assert_allclose(control, x, atol=1e-7)
    saved = x.reshape(8, 16, 128)
    restored = restore(*compress(saved))
    assert np.min((restored * saved).sum(-1)) > 0.999
    np.testing.assert_array_equal(album(order, np.zeros_like(raw[order])), 0)


@pytest.mark.parametrize("bad", [0, -1, np.nan, np.inf])
def test_bad_attention(bad):
    w = np.ones((2, 3, 4, 5))
    v = np.ones((3, 4, 5, 6))
    w[1, 1, 1] = bad
    with pytest.raises(ValueError):
        focus(w, v)
    with pytest.raises(ValueError):
        focus(np.ones_like(w), v[..., 1:, :])
    with pytest.raises(ValueError):
        album(w, v)
