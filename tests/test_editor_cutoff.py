"""Cross-check the cutoff objective against literal sets and finite differences."""

from itertools import combinations

import numpy as np
import pytest

from evals.selection.cutoff import compare, normalize


def exhaustive(scores, ballot, fixed, slots, required, event):
    options = []
    for subset in combinations(range(len(scores)), slots):
        if not set(np.flatnonzero(fixed)) <= set(subset):
            continue
        hits = len(set(ballot).intersection(subset))
        total = sum(scores[j] for j in subset)
        penalty = max(0, required - hits)
        bonus = 0.2 * (bool(penalty) if event else penalty)
        indicator = np.isin(np.arange(len(scores)), subset)
        options.append((total, hits, bonus, indicator))
    first = max(
        (row for row in options if row[1] >= required), key=lambda t: (t[0], t[1])
    )
    second = max(options, key=lambda t: (t[0] + t[2], t[1]))
    return (
        second[0] + second[2] - first[0],
        second[3].astype(float) - first[3],
        first[1],
        second[1],
    )


@pytest.mark.parametrize("event", [False, True])
@pytest.mark.parametrize("slots,required", [(3, 2), (4, 3), (5, 4), (8, 3), (9, 2)])
def test_sets_match_direct_enumeration(slots, required, event):
    rng = np.random.default_rng(42)
    x = rng.normal(size=(12, 9))
    y = np.stack([rng.choice(9, 4, replace=False) for _ in x])
    mask = np.zeros_like(x, dtype=bool)
    for i in range(len(x)):
        mask[i, : i % (slots - required + 1)] = True
    result = compare(x, y, fixed=mask, slots=slots, required=required, event=event)
    for i in range(len(x)):
        loss, g, m, n = exhaustive(x[i], y[i], mask[i], slots, required, event)
        assert result.loss[i] == pytest.approx(loss, abs=1e-12)
        np.testing.assert_array_equal(result.gradient[i], g)
        assert (result.reference_count[i], result.competing_count[i]) == (m, n)
    np.testing.assert_array_equal(result.gradient[mask], 0)


def test_ties_prefer_more_hits_then_earlier_photos():
    x = np.zeros((1, 6))
    result = compare(x, [[3, 4, 5]], slots=3, required=2, event=True)
    assert result.reference_count.tolist() == [3]
    assert result.competing_count.tolist() == [1]
    np.testing.assert_array_equal(result.gradient, [[1, 1, 0, 0, -1, -1]])
    assert result.loss.tolist() == [0.2]
    control = compare(x, [[3, 4, 5]], slots=3, required=2, margin=0)
    np.testing.assert_array_equal(control.gradient, 0)
    assert control.loss.tolist() == [0.0]


def test_nothing_to_repair():
    x = np.arange(100, dtype=float)[None]
    y = np.arange(90, 100)[None]
    for fixed in [None, x >= 70, x >= 90]:
        answer = compare(x, y, fixed=fixed)
        np.testing.assert_equal(answer.loss, [0.0])
        np.testing.assert_array_equal(answer.gradient, 0)


def test_combined_derivative_and_invariances():
    rng = np.random.default_rng(218)
    x = rng.normal(size=(8, 100, 3))
    ballots = np.stack([rng.choice(100, 10, replace=False) for _ in x])
    fixed = np.broadcast_to(np.arange(100) < 15, x.shape[:2])

    def value(x, ballots, fixed):
        z = normalize(x)
        result = compare(z.scores, ballots, fixed=fixed)
        return result.loss, z.backward(result.gradient)

    loss, g = value(x, ballots, fixed)
    direction = rng.normal(size=x.shape)
    delta = direction * 1e-6
    numerical = (
        value(x + delta, ballots, fixed)[0] - value(x - delta, ballots, fixed)[0]
    ) / 2e-6
    np.testing.assert_allclose(
        numerical, (g * direction).sum(axis=(1, 2)), atol=2e-8, rtol=0.0
    )
    np.testing.assert_allclose(g.sum(1), 0, atol=1e-12)
    np.testing.assert_allclose((g * x).sum(1), 0, atol=1e-12)
    order = rng.permutation(100)
    scale = np.array([0.3, 1.0, 2.0])
    transformed = x[:, order] * scale + [3, 4, -2]
    other, d = value(transformed, np.argsort(order)[ballots], fixed[:, order])
    np.testing.assert_allclose(loss, other, rtol=0, atol=1e-12)
    np.testing.assert_allclose(g[:, order], d * scale, rtol=0, atol=1e-12)


def test_invalid_or_infeasible():
    x = np.zeros((1, 100))
    y = np.arange(10)[None]
    for kw in [
        dict(slots=8),
        dict(required=11),
        dict(margin=-1),
        dict(fixed=x),
        dict(fixed=x == 0),
        dict(fixed=np.arange(100)[None] >= 75),
    ]:
        with pytest.raises(ValueError):
            compare(x, y, **kw)
    for choices in [np.ones_like(y), y - 1, y + 99, y.astype(float)]:
        with pytest.raises(ValueError):
            compare(x, choices)
    with pytest.raises(ValueError):
        normalize(np.full((1, 100, 3), np.nan))
    with pytest.raises(ValueError):
        normalize(x)


def test_constant_inputs_have_finite_gradients():
    t = normalize(np.ones((2, 6, 3)))
    np.testing.assert_array_equal(t.scores, 0)
    np.testing.assert_array_equal(t.backward(np.ones((2, 6))), 0)
    with pytest.raises(ValueError):
        t.backward(np.zeros((1, 6)))
