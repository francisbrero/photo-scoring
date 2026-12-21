"""Check half assignments and recombination without photos or learned weights."""

import hashlib

import numpy as np
import pytest

from evals.selection.halves import halves, combine


def test_repeated_halves_use_every_photo_and_respect_the_pairs():
    ids = [f"{i:064x}" for i in range(100)]
    group = np.arange(100) // 2
    sim = np.where(group[:, None] == group[None, :], 1.0, 0.0)
    a = halves(ids, sim)
    assert a.shape == (3, 8, 100) and a.dtype == np.bool_
    assert (a.sum(2) == 50).all()
    assert np.all(a[1, :, ::2] != a[1, :, 1::2])
    assert np.all(a[2, :, ::2] == a[2, :, 1::2])
    for step in range(8):

        def priority(j):
            return hashlib.sha256(f"half-v1/{step}/{ids[j]}".encode()).hexdigest()

        order = sorted(range(100), key=priority)
        assert np.all(a[0, step, order[:50]])
        seen = set()
        for frame in order:
            mate = frame ^ 1
            if mate in seen:
                continue
            assert a[1, step, frame]
            assert a[2, step, frame] == (len(seen) < 25)
            seen.add(frame)


def test_ties_and_reordering_do_not_change_any_partition():
    rng = np.random.default_rng(411)
    ids = [f"{i:064x}" for i in range(100)]
    m = rng.integers(10, size=(100, 100))
    perm = rng.permutation(len(ids))
    for sim in (np.ones_like(m), m + m.T):
        expected = halves(ids, sim)
        actual = halves(np.array(ids)[perm], sim[perm][:, perm])
        np.testing.assert_equal(actual, expected[:, :, perm])
    with pytest.raises(ValueError):
        halves(ids, m)
    with pytest.raises(ValueError):
        halves([ids[0]] * 100, np.ones_like(m))


def test_recombination_matches_the_scale_of_each_album_and_handles_ties():
    x = np.arange(12).reshape(3, 4)
    rows = np.stack([x * 0.12, -x * 0.03])
    np.testing.assert_allclose(combine(x, rows, 0.0), x, atol=1.0e-9)
    np.testing.assert_equal(combine(x, rows * 0, 1.0), x)
    new = combine(x, rows, -1.0)
    np.testing.assert_allclose(new, x[:, ::-1], atol=1.0e-9)
    with pytest.raises(ValueError):
        combine(x, rows[:, :, :-1], 0.0)
