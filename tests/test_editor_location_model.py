import numpy as np
import pytest

from evals.selection import changed_areas, location_model as model, locations


def test_location_votes_are_row_major_with_uniform_uncertainty():
    v = model.targets([("D1", "B3"), ("XX", "XX"), ("XX", "A4")])
    np.testing.assert_array_equal(np.where(v[0])[0], [3, 9])
    np.testing.assert_allclose(v[1], 1 / 16)
    assert v[2, 12] == 17 / 32
    np.testing.assert_allclose(v.sum(1), 1)
    np.testing.assert_allclose(model.prior(v), (1 + v.sum(0)) / 19)
    np.testing.assert_array_equal(
        model.targets([(k, k) for k in locations.CELLS]), np.eye(16)
    )


def test_equal_cells_are_zero_and_permutations_preserve_distances():
    x = np.arange(128, dtype="f").reshape(2, 16, 4) + 0.125
    x[0] = [0.913, 0.12, 0.43, 0.01]
    y = model.center(x)
    np.testing.assert_array_equal(y[0], 0)
    np.testing.assert_allclose(np.linalg.norm(y[1], axis=1), 1)
    order = np.random.default_rng(16).permutation(16)
    np.testing.assert_allclose(model.center(x[:, order]), y[:, order], atol=2.0e-6)
    np.testing.assert_allclose(model.center(x * 2), y)


def test_location_derivatives_and_block_additivity():
    rng = np.random.default_rng(256)
    x = model.center(rng.uniform(size=(3, 16, 7))).astype(float)
    y = model.targets([("A1", "C4"), ("A1", "XX"), ("B2", "D1")])
    prior = np.log(model.prior(y))
    w = rng.standard_normal(7)

    def loss(v):
        return model.contribution(x, y, v, prior)[0]

    value, grad = model.contribution(x, y, w, prior)
    ref = []
    for direction in np.eye(7):
        delta = direction * 1.0e-5
        ref.append((loss(w + delta) - loss(w - delta)) / 2.0e-5)
    np.testing.assert_allclose(grad, ref, rtol=0.0, atol=2.0e-9)
    parts = [model.contribution(x[j : j + 1], y[j : j + 1], w, prior) for j in range(3)]
    assert sum(row[0] for row in parts) == pytest.approx(value)
    np.testing.assert_allclose(sum(row[1] for row in parts), grad)
    logits = x @ w + prior
    np.testing.assert_allclose(
        model.log_probs(logits + 12000), model.log_probs(logits), atol=2.0e-12
    )


def test_count_votes_and_agreed_photos_separately_and_require_both_checks():
    votes = [("XX", "XX"), ("D3", "D3"), ("A1", "B2"), ("B2", "XX")]
    a = np.zeros((4, 16))
    b = a.copy()
    b[1, 11] = 1
    b[2:, 5] = 1
    r = model.compare(votes, a, b)
    assert r["eligible"]
    assert r["local"]["n"] == 5 and r["local"]["prior"]["correct"] == 1
    assert r["local"]["learned"]["correct"] == 4
    assert r["outside"]["n"] == 3 and r["outside"]["learned"]["correct"] == 2
    assert r["agreed"]["n"] == 1 and r["agreed"]["learned"]["correct"] == 1
    assert r["local"]["prior"]["loss"] == pytest.approx(np.log(16))
    b[2, 5] = 100
    assert not model.compare(votes, a, b)["eligible"]
    c = model.compare([("XX", "XX")], a[:1], b[:1])
    assert not c["eligible"] and c["local"]["prior"]["loss"] is None


def test_weighted_match_and_uniform_contrast():
    rng = np.random.default_rng(257)
    x = rng.normal(size=(2, 16, 4))
    p = rng.permutation(16)
    perm = np.stack([p, p.argsort()])[:, None]
    pairs = changed_areas.Matches(
        np.array([[1], [0]]), np.eye(2), perm, np.ones((2, 1, 16, 16))
    )
    q = np.zeros((2, 16))
    q[0, 5] = np.log(3)
    v = model.summaries(x, pairs, q)
    w = np.exp(q[0]) / 18
    diff = x[0] - x[1, p]
    np.testing.assert_allclose(v["area"][0], w @ x[0])
    np.testing.assert_allclose(v["local"][0], w @ x[0] - x[0].mean(0))
    np.testing.assert_allclose(v["difference"][0], w @ diff)
    np.testing.assert_allclose(v["contrast"][0], (w - 1 / 16) @ diff)
    np.testing.assert_allclose(v["contrast"][1], 0, atol=2.0e-14)
    np.testing.assert_allclose(v["local"][1], 0, atol=2.0e-14)


@pytest.mark.parametrize(
    "func,argument",
    [
        (model.targets, []),
        (model.targets, [("A1", "D0")]),
        (model.prior, np.zeros((2, 16))),
        (model.prior, np.full((1, 16), np.nan)),
        (model.log_probs, np.ones((3, 15))),
        (model.log_probs, np.full((1, 16), np.inf)),
        (model.center, np.empty((2, 0, 10))),
    ],
)
def test_location_inputs(func, argument):
    with pytest.raises(ValueError):
        func(argument)
