import numpy as np
import pytest

from evals.selection import gaze


@pytest.mark.parametrize("size", [1, 4, 20])
def test_exposure_once_per_position_and_round(size):
    ids = [str(i) for i in range(100)]
    first = gaze.layouts(ids, size)
    assert first.shape == (100, size)
    assert np.array_equal(first, 99 - gaze.layouts(ids[::-1], size))
    assert np.all(np.sort(first, axis=0) == np.arange(100)[:, None])
    assert np.all(np.sort(first.reshape(size, 100)) == np.arange(100))
    assert all(len(set(row)) == size for row in first)
    if size > 1:
        assert len({tuple(sorted(row)) for row in first}) > 100 // size


def test_reject_ambiguous_layouts():
    with pytest.raises(ValueError):
        gaze.layouts(["a"] * 100, 4)
    for cells in (0, -1, False, 3, 5, 25, 100):
        with pytest.raises(ValueError):
            gaze.layouts([str(i) for i in range(100)], cells)


def test_padding_and_location_do_not_change_equal_thumbnails():
    log = np.ones((320, 416))
    log[:, :8] = 1000
    log[:, -8:] = -1000
    masks = np.zeros((20, 80, 80), dtype=bool)
    masks[:, 20:60, :] = True
    a, b = gaze.measure(log, masks)
    np.testing.assert_allclose(a[:, 0], 1 / 20)
    np.testing.assert_allclose(a[:, 1], 0.5)
    np.testing.assert_allclose(b, 1 / 64)
    x = gaze.shape_features(b)
    assert x.shape == (20, 72)
    np.testing.assert_allclose(x[:, 64], np.log(64))
    np.testing.assert_allclose(x[:, 65], 1 / 64)
    np.testing.assert_allclose(x[:, 66:70:2], 0.5)
    np.testing.assert_allclose(x[:, 70], 0.25)
    np.testing.assert_allclose(x[:, 71], 28 / 64)


def test_asymmetric_page_against_separate_sums():
    rng = np.random.default_rng(42)
    a = rng.exponential(size=(320, 320))
    masks = rng.random((4, 160, 160)) < 0.61
    shares, b = gaze.measure(np.log(a), masks)
    for k in range(4):
        r, c = divmod(k, 2)
        pixels = a[160 * r : 160 * r + 160, 160 * c : 160 * c + 160]
        assert shares[k, 0] == pytest.approx(pixels.sum() / a.sum())
        assert shares[k, 1] == pytest.approx(pixels[masks[k]].sum() / pixels.sum())
        for i in range(8):
            for j in range(8):
                mass = pixels[i * 20 : i * 20 + 20, j * 20 : j * 20 + 20].sum()
                assert b[k, i, j] == pytest.approx(mass / pixels.sum())


def test_single_point_and_column_effect():
    x = np.zeros((8, 8))
    x[1, 6] = 1
    z = gaze.shape_features(x)
    np.testing.assert_equal(z[64:], [0, 1, 6.5 / 8, 0, 1.5 / 8, 0, 0, 0])
    shares = np.zeros((100, 4, 2))
    shares[:] = [[0.1, 0.5], [0.4, 0.75], [0.2, 0.6], [0.3, 0.8]]
    f = gaze.relative_features(shares)
    assert f.shape == (100, 24)
    np.testing.assert_allclose(f[:, 0], np.log([0.1, 0.4, 0.2, 0.3]).mean())
    np.testing.assert_allclose(f[:, 3:6], 0, atol=1.0e-14)
    np.testing.assert_allclose(f[:, 9:12], 0, atol=1.0e-14)
    np.testing.assert_allclose(f, gaze.relative_features(shares[:, ::-1]), atol=1.0e-14)
    shares[0, 1, 0] *= 2
    v = gaze.relative_features(shares)
    assert v[0, 0] - v[1, 0] == pytest.approx(np.log(2) / 4)
    assert v[0, 15] == pytest.approx(-0.0, abs=1.0e-14)
    assert v[0, 21] == pytest.approx(0.99 * np.log(2))


def test_invalid_maps_and_empty_pictures():
    log = np.zeros((320, 416))
    masks = np.ones((20, 80, 80), dtype=bool)
    with pytest.raises(ValueError):
        gaze.measure(log[:, :400], masks)
    with pytest.raises(ValueError):
        gaze.measure(log, np.zeros_like(masks))
    with pytest.raises(ValueError):
        gaze.measure(log, masks.astype(int))
    log[0, 8] = np.nan
    with pytest.raises(ValueError):
        gaze.measure(log, masks)
    with pytest.raises(ValueError):
        gaze.shape_features(np.zeros((8, 8)))
    with pytest.raises(ValueError):
        gaze.relative_features(np.ones((4, 20, 2)))
    with pytest.raises(ValueError):
        gaze.relative_features(np.zeros((100, 4, 2)))
