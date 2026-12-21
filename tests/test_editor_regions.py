import numpy as np
import pytest

from evals.selection.regions import cells, compress, match, restore


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


@pytest.mark.parametrize("h,w", [(1, 4), (3, 5), (5, 3), (6, 9), (8, 8), (9, 2)])
def test_fractional_area_preserves_portraits_and_thin_edges(h, w):
    rng = np.random.default_rng(515)
    x = rng.normal(size=(2, h, w, 7))
    # Fill an integer lattice with four samples across each original token.
    pixels = np.repeat(np.repeat(x, 4, axis=1), 4, axis=2)
    bins = pixels.reshape(2, 4, h, 4, w, 7).mean(axis=(2, 4))
    np.testing.assert_allclose(cells(x), unit(bins.reshape(2, 16, 7)), atol=3e-7)
    np.testing.assert_allclose(cells(x[0]), cells(x)[0], atol=2e-7)


def test_local_scales_and_zero_blocks():
    x = np.random.default_rng(56).normal(size=(3, 16, 2048))
    x[..., :64] *= 0.02
    x[0, :, -64:] = 0
    x[1, 7] = 0
    x = unit(x)
    codes, scales = compress(x)
    assert scales.shape == (3, 16, 32)
    result = restore(codes, scales)
    np.testing.assert_array_equal(result[0, :, -64:], 0)
    np.testing.assert_array_equal(result[1, 7], 0)
    np.testing.assert_allclose(
        np.sum(result * x, axis=-1), np.sum(x * x, axis=-1), atol=3e-5
    )
    # Quantization costs at most half a step, plus rounding the stored scale.
    blocks = x.astype(np.float32).reshape(*scales.shape, 64)
    exact = np.max(abs(blocks), axis=-1) / 127
    bounds = exact * 0.5 + 127 * abs(exact - scales)
    decoded = codes.reshape(blocks.shape) * scales.astype(float)[..., None]
    assert (abs(decoded - blocks) <= bounds[..., None] + 1e-8).all()
    np.testing.assert_allclose(result, unit(decoded.reshape(x.shape)), atol=3e-8)
    assert codes.dtype == np.int8 and scales.dtype == np.float16
    with pytest.raises(ValueError):
        restore(codes, scales[..., :1])
    with pytest.raises(ValueError):
        compress(x[..., :-1])


def test_other_photos_and_cell_correspondences_in_a_new_order():
    rng = np.random.default_rng(678)
    n = 11
    x = unit(rng.normal(size=(n, 16, 7))).astype(np.float32)
    s = unit(rng.normal(size=(4, n, 5)))
    sim = s @ s.transpose(0, 2, 1)
    original = match(x, sim)
    near, weights, maximum = original
    centered = unit(x.astype(float) - x.mean(axis=(0, 1), dtype=float))
    for i in range(n):
        best = sorted(set(range(n)) - {i}, key=lambda j: -sim[:, i, j].mean())
        assert near[i].tolist() == best[:4]
        for j in range(16):
            values = [centered[i, j] @ t for k in best[:4] for t in centered[k]]
            mass = np.exp(np.array(values) / 0.08)
            np.testing.assert_allclose(maximum[i, j], max(values), atol=0.00025)
            np.testing.assert_allclose(weights[i, j], mass / mass.sum(), atol=0.00025)
    p = rng.permutation(n)
    new_indices, new_weights, new_maxima = match(x[p], sim[:, p][:, :, p])
    np.testing.assert_array_equal(p[new_indices], near[p])
    np.testing.assert_allclose(new_weights, weights[p], atol=0.00025)
    np.testing.assert_allclose(new_maxima, maximum[p], atol=0.0005)


def test_constant_trip_handles_ties_and_excludes_the_current_photo():
    x = np.ones((8, 16, 3))
    s = np.ones((4, 8, 8))
    near, weights, maximum = match(x, s)
    assert all(
        list(row) == [j for j in range(8) if j != i][:4] for i, row in enumerate(near)
    )
    np.testing.assert_array_equal(weights, 1 / 64)
    np.testing.assert_array_equal(maximum, 0)
    with pytest.raises(ValueError):
        match(x[:4], s[:, :4, :4])
    with pytest.raises(ValueError):
        match(x, s[:1])


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_reject_invalid_spatial_measurements(bad):
    for op in (cells, compress):
        with pytest.raises(ValueError):
            op(np.full((5, 16, 64), bad))
    with pytest.raises(ValueError):
        match(np.ones((5, 16, 64)), np.full((4, 5, 5), bad))


def test_comparison_uses_only_the_specified_neighbor_information():
    from evals.selection.regions import pool

    rng = np.random.default_rng(42)
    x = rng.normal(size=(8, 16, 16))
    s = unit(rng.normal(size=(4, 8, 20)))
    near, weights, maxima = match(x, s @ s.transpose(0, 2, 1))
    w = {
        "region_hidden": rng.normal(size=(69, 24)) * 0.1,
        "region_bias": rng.normal(size=24) * 0.1,
        "region_query": rng.normal(size=(24, 4)) * 0.2,
    }

    def run(method, order=near, coefficients=weights, scores=maxima):
        return pool(x, order, coefficients, scores, w, method)

    a = run("mean").reshape(len(x), 4, 40)
    v = x.mean(axis=1)
    for i in range(4):
        np.testing.assert_allclose(a[:, i, :16], v - v.mean(axis=0), atol=1e-14)
    b = run("focus")
    assert not np.allclose(b, a.reshape(len(x), -1))
    for name in ("mean", "focus"):
        np.testing.assert_array_equal(
            run(name), run(name, near * 0, weights * 0, maxima * 0)
        )

    flat = np.ones_like(weights)
    zero = np.zeros_like(maxima)
    np.testing.assert_allclose(
        run("neighbors"), run("matched", near, flat, zero), atol=1e-14
    )
    assert not np.allclose(run("neighbors"), run("matched"))
    for name in ("mean", "focus", "neighbors", "matched"):
        np.testing.assert_allclose(run(name).mean(0), 0, atol=1e-14)
        p = rng.permutation(len(x))
        perm = pool(x[p], np.argsort(p)[near[p]], weights[p], maxima[p], w, name)
        np.testing.assert_allclose(perm, run(name)[p], atol=1e-14)

    with pytest.raises(ValueError):
        run("neighbors", near * 0)
    with pytest.raises(ValueError):
        run("matched", near, weights * 0)
    with pytest.raises(ValueError):
        run("invalid")
