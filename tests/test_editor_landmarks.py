import itertools

import numpy as np
import pytest

from evals.selection import landmarks


def test_reciprocal_matches():
    rng = np.random.default_rng(763)
    for m, n in [(0, 0), (1, 2), (2, 1), (12, 24), (144, 141)]:
        x = rng.normal(size=(m, 24))
        y = rng.normal(size=(n, 24))
        planted = min(m, n) // 2
        y[:planted] += 5 * x[:planted]
        y[:planted] /= 5
        i, j = landmarks.neighbors(x, y)
        if min(m, n) < 2:
            assert len(i) == len(j) == 0
            continue
        d = np.linalg.norm(x[:, None] - y, axis=2)
        direct = [
            (a, b)
            for a, b in enumerate(d.argmin(axis=1))
            if a == d[:, b].argmin()
            and d[a, b] < 0.8 * sorted(d[a])[1]
            and d[a, b] < 0.8 * sorted(d[:, b])[1]
        ]
        assert list(zip(i, j, strict=True)) == direct
        reverse = landmarks.neighbors(y, x)
        assert sorted(zip(*reverse, strict=True)) == sorted((b, a) for a, b in direct)


def test_tied_locations():
    x = np.array([[0.0], [1.0], [1.0], [5.0]])
    y = np.array([[0.0], [1.0], [3.0], [7.0]])
    assert list(zip(*landmarks.neighbors(x, y), strict=True)) == [(0, 0)]


def test_blanks_and_rejected_anchors():
    x = np.arange(6) * (0.03 + 0.01j)
    for a, b in [(x[:3], x[:3]), (x / 8, x / 8), (x, x * 2.6), (x, x * 0.38)]:
        ids, scale, offset, error = landmarks.align(a, b)
        assert not len(ids)
        assert scale == offset == error == 0


def test_rotation_clutter_and_copies():
    rng = np.random.default_rng(5322)
    x = rng.random(82) + 1j * rng.random(82)
    y = (0.85 + 0.42j) * x + 0.15 - 0.2j
    y[::3] += 0.55
    ids, a, b, error = landmarks.align(x, y)
    np.testing.assert_array_equal(ids, np.flatnonzero(np.arange(len(x)) % 3))
    assert a == pytest.approx(0.85 + 0.42j)
    assert b == pytest.approx(0.15 - 0.2j)
    assert 0 <= error < 1e-25
    ids, a, b, error = landmarks.align(x, x)
    assert len(ids) == len(x)
    assert a == pytest.approx(1) and b == pytest.approx(0)


def test_noisy_matches_against_direct_rigid_fit():
    rng = np.random.default_rng(99101)
    for _ in range(20):
        x = rng.uniform(0, 1, (20, 2))
        y = x @ np.array([[0.8, 0.4], [-0.4, 0.8]]) + rng.normal(0, 0.009, x.shape)
        y[:6] = rng.uniform(0, 1, (6, 2))
        best = (0, 0)
        expected = []
        for i, j in itertools.combinations(range(len(x)), 2):
            u, v = x[j] - x[i], y[j] - y[i]
            p, q = np.linalg.norm(u), np.linalg.norm(v)
            if min(p, q) < 0.04 or not 0.4 <= q / p <= 2.5:
                continue
            angle = np.arctan2(*v[::-1]) - np.arctan2(*u[::-1])
            c, s = np.cos(angle), np.sin(angle)
            mapped = (x - x[i]) @ np.array([[c, s], [-s, c]]) * q / p + y[i]
            err = np.linalg.norm(y - mapped, axis=1) * np.sqrt(p / q)
            take = np.flatnonzero(err <= 0.015)
            key = len(take), -np.mean(err[take] ** 2)
            if len(take) >= 4 and key > best:
                best = key
                expected = take
        ids, _, _, error = landmarks.align(x @ [1, 1j], y @ [1, 1j])
        np.testing.assert_array_equal(ids, expected)
        assert error == pytest.approx(-best[1])


def test_support_and_spread():
    a, b = landmarks.strengths(
        np.array([0, 4, 9, 144], dtype=np.uint8), [0, 16, 64, 256]
    )
    assert a[0] == b[0] == 0
    assert a[2] == pytest.approx(1 - np.exp(-1))
    np.testing.assert_allclose(b, a * [0, 0.25, 0.5, 1])
    assert 0 < a[1] < a[2] < a[3] < 1
