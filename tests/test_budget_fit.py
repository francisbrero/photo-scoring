"""Check the differentiable budget independently of the training data."""

import numpy as np
import pytest


@pytest.mark.parametrize("slots", [1, 5, 30, 99])
def test_each_trip_keeps_its_budget_under_permutation_and_shift(slots):
    mx = pytest.importorskip("mlx.core")
    from evals.selection.fit_budget import inclusion

    rng = np.random.default_rng(42)
    scores = rng.normal(size=(4, 100)).astype("f")
    scores[0] = 0
    scores[1, 0] = 60
    perm = rng.permutation(100)
    with mx.stream(mx.cpu):
        prob = np.array(inclusion(mx.array(scores), slots))
        other = np.array(inclusion(mx.array(scores[:, perm] + 8), slots))
        np.testing.assert_allclose(prob.sum(1, dtype=np.float64), slots, atol=2e-5)
        np.testing.assert_allclose(prob[0], slots / 100, atol=1e-6)
        np.testing.assert_allclose(prob[:, perm], other, atol=2e-6)
        assert np.all((0 <= prob) & (prob <= 1))
        assert np.all(np.diff(np.take_along_axis(prob, scores.argsort(), axis=1)) >= 0)


def test_cutoff_derivative_matches_symmetric_finite_differences():
    mx = pytest.importorskip("mlx.core")
    from evals.selection.fit_budget import inclusion

    rng = np.random.default_rng(131)
    scores = rng.normal(size=(2, 8)).astype("f")
    votes = mx.array(
        [
            [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0],
        ]
    )

    def hits(s):
        return mx.sum(inclusion(s, 3) * votes)

    with mx.stream(mx.cpu):
        analytic = np.asarray(mx.grad(hits)(mx.array(scores)))
        numeric = np.zeros_like(analytic)
        for index in np.ndindex(numeric.shape):
            delta = np.zeros_like(scores)
            delta[index] = 0.005
            numeric[index] = (
                hits(mx.array(scores + delta)) - hits(mx.array(scores - delta))
            ).item() / 0.01
        np.testing.assert_allclose(analytic, numeric, atol=1e-4)
        np.testing.assert_allclose(analytic.sum(axis=1), 0, atol=5e-7)
        assert (analytic[np.asarray(votes).astype(bool)] > 0).all()


def test_extra_objectives_use_the_requested_choices_and_slots():
    mx = pytest.importorskip("mlx.core")
    from evals.selection.fit_budget import inclusion, objective

    with mx.stream(mx.cpu):
        s = mx.zeros((2, 100, 3))
        y = mx.stack([mx.arange(100) < n for n in (5, 10, 30)], axis=1)
        y = mx.broadcast_to(y, s.shape).astype(mx.float32)
        for name, value in [
            ("five", -0.05 * 0.05),
            ("ten", -0.10 * 0.30),
            ("joint", -0.10 * 0.30),
            ("both", -0.05 * 0.05 - 0.10 * 0.30),
            ("album", 0.5 * np.log(100) * (0.05 * 0.32 + 0.10 * 0.42 + 0.30 * 0.26)),
        ]:
            loss = objective(name)
            assert loss(s, y).item() == pytest.approx(value, abs=1e-6)
            grad = mx.grad(loss)(s, y)
            assert mx.all(mx.isfinite(grad)).item()
            assert loss(s - grad * 100, y).item() < value
        with pytest.raises(ValueError):
            objective("test-only")
        for size in (0, 100, 101):
            with pytest.raises(ValueError):
                inclusion(s[:, :, 0], size)
        with pytest.raises(ValueError):
            inclusion(s, 30)
        with pytest.raises(ValueError):
            inclusion(s[:, :, 0], 30, 0)
