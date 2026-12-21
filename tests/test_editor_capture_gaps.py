"""Elapsed time supplies no identity, file order, or absolute date."""

import numpy as np
import pytest

from evals.selection import capture_gaps as cg


def trip():
    t = np.array([0, 5, 5, 29, 312, 481, 7202, 2 * 86400])
    rng = np.random.default_rng(16)
    x = rng.normal(size=(len(t), 5))
    x /= np.linalg.norm(x, axis=1, keepdims=True)
    return t, x @ x.T, rng.random((len(t), 3))


def test_no_calendar_or_order_dependency():
    t, sim, p = trip()
    ix = np.array([5, 2, 3, 7, 1, 6, 0, 4])
    result = cg.columns(t, sim, p)
    alt = cg.columns(t[ix] + 12960000, sim[np.ix_(ix, ix)], p[ix])
    np.testing.assert_allclose(alt, result[ix], atol=1.0e-10)
    swapped = cg.columns(t.max() - t, sim, p)
    for start in range(0, cg.CLOCK_COLUMNS, 4):
        np.testing.assert_allclose(
            swapped[:, :, start], result[:, :, start + 1], atol=1.0e-12
        )
    np.testing.assert_allclose(
        swapped[:, :, cg.CLOCK_COLUMNS :], result[:, :, cg.CLOCK_COLUMNS :]
    )


def test_ties_split_and_no_self_vote():
    t, sim, p = trip()
    out = cg.columns(t, sim, p)
    before = np.array(
        [
            sum(
                np.exp(-(v - other) / 5) if other < v else 0.5 if other == v else 0
                for j, other in enumerate(t)
                if i != j
            )
            for i, v in enumerate(t)
        ]
    )
    np.testing.assert_allclose(out[:, 0, 0], (before - before.mean()) / before.std())
    np.testing.assert_allclose(
        out[1, :, : cg.CLOCK_COLUMNS], out[2, :, : cg.CLOCK_COLUMNS]
    )
    varied = sim.copy()
    np.fill_diagonal(varied, -1.0)
    np.testing.assert_equal(out, cg.columns(t, varied, p))


def test_held_estimates_are_never_combined():
    t, sim, p = trip()
    together = cg.columns(t, sim, p)
    for i in range(3):
        single = cg.columns(t, sim, p[:, i : i + 1])
        np.testing.assert_allclose(single[:, 0], together[:, i], atol=1.0e-10)
    assert np.abs(together).max() <= 5.0


def test_degenerate_clock_and_invalid_input():
    t, sim, p = trip()
    flat = cg.columns(t * 0, np.ones_like(sim), p * 0)
    np.testing.assert_allclose(flat, 0.0, atol=1.0e-9)
    with pytest.raises(ValueError):
        cg.columns(t[:-1], sim, p)
    with pytest.raises(ValueError):
        cg.columns(t, sim, p + 1.0)
    with pytest.raises(ValueError):
        cg.columns(t, np.full_like(sim, np.nan), p)
