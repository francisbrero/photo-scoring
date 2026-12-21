"""Tests for numerical replay from saved measurements, without photo I/O."""

import numpy as np
import pytest

from evals.selection import context_replay as replay


def test_masks_exclude_missing_pilot_and_region():
    folds = np.arange(20) % 5
    present = np.arange(20) != 7
    mask = replay.exclusions(folds, present)
    assert mask.shape == (5, 20)
    for i, fold in enumerate(folds):
        assert np.array_equal(mask[:, i], (np.arange(5) != fold) & (i not in (0, 7)))
    assert present[0]
    with pytest.raises(ValueError):
        replay.exclusions(folds, np.zeros_like(present))
    with pytest.raises(ValueError):
        replay.exclusions(folds[:4], present[:4])


def test_summary_groups_match_direct_concatenation():
    rng = np.random.default_rng(16)
    raw = rng.normal(size=(11, 16, 7))
    before = raw.copy()
    fields = replay.standardize(raw)
    groups = dict(replay.group_blocks(fields))
    assert len(groups) == 21
    for name, value in groups.items():
        assert value.shape == (11, 7 if len(replay.GROUPS[name]) == 1 else 28)
        np.testing.assert_allclose(value.mean(0), 0, atol=2e-7)
        np.testing.assert_allclose(np.mean((value**2).sum(1)), 1.0, atol=2e-6)
    np.testing.assert_array_equal(
        groups["focusAll"],
        0.5 * np.hstack([groups[f"focus{n}"] for n in (7, 12, 20, 28)]),
    )
    np.testing.assert_array_equal(
        groups["late"],
        0.5
        * np.hstack(
            [groups[f"{name}28"] for name in ("picture", "end", "focus", "difference")]
        ),
    )
    idx = rng.permutation(len(raw))
    np.testing.assert_allclose(replay.standardize(raw[idx]), fields[:, idx], atol=2e-7)
    assert np.array_equal(before, raw)
    assert not replay.standardize(np.ones_like(raw)).any()


@pytest.mark.parametrize(
    "bad", [np.ones((4, 4, 8)), np.zeros((1, 16, 8)), np.full((2, 16, 8), np.nan)]
)
def test_bad_inputs(bad):
    with pytest.raises(ValueError):
        replay.standardize(bad)


def test_targets_have_zero_influence_from_exclusions():
    rng = np.random.default_rng(1986)
    present = np.arange(14) != 9
    train = replay.exclusions(np.arange(14) % 5, present)
    votes = rng.random((14, 17, 3))
    exact = rng.random((14, 17))
    prior = rng.random((5, 14, 17, 5))
    b, w = replay.targets(votes, exact, prior, train)
    assert w.shape == b.shape == (238, 30)
    for i, j in np.ndindex(5, 14):
        sub = np.s_[17 * j : 17 * (j + 1), 6 * i : 6 * (i + 1)]
        if not train[i, j]:
            assert not b[sub].any() and not w[sub].any()
        else:
            p = np.column_stack([prior[i, j], np.full(17, 0.1)])
            y = np.column_stack(
                [votes[j], exact[j], votes[j, :, 1] ** 2, votes[j, :, 1]]
            )
            np.testing.assert_allclose(b[sub], y - p, atol=1e-7)
            np.testing.assert_allclose(w[sub], p * (1 - p), atol=1e-7)
    with pytest.raises(ValueError):
        replay.targets(votes, exact, prior[:3], train)
    prior[0, 0, 0, 0] = np.inf
    with pytest.raises(ValueError):
        replay.targets(votes, exact, prior, train)


def test_batched_steps_match_independent_ridge_solves():
    rng = np.random.default_rng(4)
    x = rng.normal(size=(110, 11)) * 0.14
    w = rng.uniform(0, 0.25, (110, 30))
    w[::4] = 0
    b = rng.normal(size=w.shape)
    b[w == 0] = 0
    b[:, 4] = 0
    blocks = np.array_split(np.arange(len(x)), 7)
    rhs = sum(x[ix].T @ b[ix] for ix in blocks)
    it = replay.Iteration.start(rhs)
    for _ in range(13):
        product = 1.5 * it.direction
        for ix in blocks:
            product += x[ix].T @ (w[ix] * (x[ix] @ it.direction))
        it.step(product)
    for i in range(w.shape[1]):
        matrix = x.T @ (w[:, i, None] * x) + 1.5 * np.eye(11)
        expected = np.linalg.solve(matrix, x.T @ b[:, i])
        np.testing.assert_allclose(it.beta[:, i], expected, atol=3e-7)
    with pytest.raises(ValueError):
        replay.Iteration.start(rhs).step(-rhs)


def test_reject_invalid_products():
    with pytest.raises(ValueError):
        replay.Iteration.start(np.array([np.nan]))
    it = replay.Iteration.start(np.eye(3))
    with pytest.raises(ValueError):
        it.step(np.eye(4))
