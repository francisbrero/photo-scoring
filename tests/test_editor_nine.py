from itertools import combinations
from math import comb

import numpy as np
import pytest

from evals.selection.nine import evaluate


def brute(x, order, slots, required, temperature, kind):
    sets = np.array(list(combinations(range(len(x)), slots)))
    indicator = np.zeros((len(sets), len(x)))
    indicator[np.arange(len(sets))[:, None], sets] = 1
    overlap = indicator[:, order].sum(axis=1).astype(int)
    logits = indicator @ x / temperature
    p = np.exp(logits - max(logits))
    p /= sum(p)
    event = overlap >= required
    if kind == "log":
        loss = -np.log(p[event].sum()) / len(x)
        delta = (p - p * event / p[event].sum()) / len(x)
    else:
        reward = overlap / len(x) if kind == "hits" else event / len(order)
        loss = -p @ reward
        delta = p * (-loss - reward)
    return loss, delta @ indicator / temperature, np.bincount(overlap, weights=p)


@pytest.mark.parametrize("kind", ["log", "hits", "chance"])
def test_all_subsets_and_gradients(kind):
    rng = np.random.default_rng(1287)
    for count, slots, n, goal in [
        (6, 3, 2, 2),
        (8, 4, 4, 3),
        (10, 6, 3, 1),
        (13, 5, 4, 4),
    ]:
        x = rng.normal(size=(5, count))
        ids = np.stack([rng.permutation(count)[:n] for _ in x])
        kwargs = dict(slots=slots, required=goal, temperature=0.73, kind=kind)
        loss, grad, probabilities = evaluate(x, ids, **kwargs)
        direct = [brute(a, b, **kwargs) for a, b in zip(x, ids, strict=True)]
        for actual, expected in zip(
            (loss, grad, probabilities), zip(*direct, strict=True), strict=True
        ):
            np.testing.assert_allclose(
                actual, np.stack(expected), atol=1.0e-13, rtol=0.0
            )
        step = 1.0e-5
        for j in range(count):
            dx = np.eye(count)[j] * step
            check = (
                evaluate(x + dx, ids, **kwargs).loss
                - evaluate(x - dx, ids, **kwargs).loss
            ) / (2 * step)
            np.testing.assert_allclose(grad[:, j], check, atol=2.0e-10, rtol=0.0)


def test_uniform_weights_are_hypergeometric():
    scores = np.ones((1, 100))
    ids = np.arange(10)[None, :]
    loss, grad, p = evaluate(scores, ids)
    expected = [comb(10, k) * comb(90, 30 - k) / comb(100, 30) for k in range(11)]
    np.testing.assert_allclose(p[0], expected, atol=1.0e-13, rtol=0.0)
    assert (grad[0, :10] < 0).all() and (grad[0, 10:] > 0).all()
    assert abs(grad.sum()) < 2.0e-14
    assert loss[0] == pytest.approx(-np.log(sum(expected[9:])) / 100)


@pytest.mark.parametrize("kind", ["log", "hits", "chance"])
def test_trip_distribution_and_invariances(kind):
    rng = np.random.default_rng(819)
    scores = rng.normal(size=(16, 100)) * 3.2
    selected = np.stack([rng.permutation(100)[:10] for _ in scores])
    order = rng.permutation(100)
    a = evaluate(scores, selected, kind=kind)
    b = evaluate(
        scores[:, order] + 103.5, np.argsort(order)[selected[:, ::-1]], kind=kind
    )
    np.testing.assert_allclose(a.probabilities, b.probabilities, atol=2.0e-13, rtol=0.0)
    np.testing.assert_allclose(a.gradient[:, order], b.gradient, atol=1.0e-13, rtol=0.0)
    np.testing.assert_allclose(a.loss, b.loss, atol=1.0e-13, rtol=0.0)
    np.testing.assert_allclose(a.probabilities.sum(1), 1.0, atol=1.0e-14, rtol=0.0)
    np.testing.assert_allclose(a.gradient.sum(1), 0.0, atol=1.0e-13, rtol=0.0)


def test_validation():
    selected = np.arange(10)[None]
    x = np.arange(100)[None]
    for ids in [
        selected.astype(float),
        selected - 1,
        selected + 91,
        selected * 0,
        selected[0],
    ]:
        with pytest.raises(ValueError):
            evaluate(x, ids)
    for kwargs in [
        dict(slots=9),
        dict(required=11),
        dict(kind="ad hoc"),
        dict(temperature=0),
    ]:
        with pytest.raises(ValueError):
            evaluate(x, selected, **kwargs)
    with pytest.raises(FloatingPointError):
        evaluate(x * 1000, selected)
