"""Short edits are censored at ten. They cannot rule out a slot in thirty."""

import numpy as np
import pytest

from evals.selection import edit_stages as stages


def ballots():
    return [list(range(1, 11)), list(range(1, 31)), list(range(70, 100))]


def expected(raw, order):
    value = raw - stages._BASE
    prior = np.array(
        [0.5, 1 / 3, 0.3] if order == "shortlist" else [0.05, 5 / 95, 20 / 90]
    )
    a, b, c = (1 / (1 + (1 - prior) / prior * np.exp(-value))).T
    if order == "shortlist":
        return np.stack([a * b * c, (1 - a) * b * c, (1 - b) * c, 1 - c], axis=1)
    return np.stack(
        [a, (1 - a) * b, (1 - a) * (1 - b) * c, (1 - a) * (1 - b) * (1 - c)], axis=1
    )


@pytest.mark.parametrize("order", stages.ORDERS)
def test_masses_marginals_and_initial_probabilities(order):
    raw = np.random.default_rng(103).normal(size=(100, 3))
    raw[0] = stages._BASE
    categories = np.exp(np.stack(stages.log_masses(raw, order), axis=1))
    np.testing.assert_allclose(categories, expected(raw, order))
    np.testing.assert_allclose(categories.sum(1), 1.0)
    cumulative = 1 / (1 + np.exp(-stages.cumulative(raw, order)))
    np.testing.assert_allclose(cumulative, categories.cumsum(axis=1)[:, :3])
    np.testing.assert_allclose(cumulative[0], [0.05, 0.10, 0.30])


@pytest.mark.parametrize("order", stages.ORDERS)
def test_likelihood_equals_sum_over_each_observed_edit(order):
    raw = np.random.default_rng(88).normal(size=(100, 3))
    probabilities = expected(raw, order)
    terms = []
    for edit in ballots():
        for photo, probs in enumerate(probabilities, 1):
            if photo in edit:
                terms.append(
                    probs[0 if photo in edit[:5] else 1 if photo in edit[:10] else 2]
                )
            else:
                terms.append(probs[3] if len(edit) == 30 else sum(probs[2:]))
    target = stages.observations(ballots())
    np.testing.assert_allclose(target.sum(1), 1.0)
    np.testing.assert_allclose(
        stages.loss(raw, target, order), -np.log(terms).mean(), rtol=1.0e-7
    )


def test_missing_extension_does_not_contribute_negative_evidence():
    short = stages.observations([ballots()[0]])
    assert np.all(short[10:, 4] == 1.0) and not short[:, 2:4].any()
    z = np.broadcast_to(stages._BASE, (100, 3)).copy()
    a = stages.loss(z, short, "favorites")
    z[:, 2] += 50
    assert stages.loss(z, short, "favorites") == pytest.approx(a)
    assert stages.loss(z, stages.observations([ballots()[1]]), "favorites") > a


@pytest.mark.parametrize("order", stages.ORDERS)
def test_extreme_logits_stay_finite(order):
    z = np.random.default_rng(5).choice([-10000.0, 10000.0], size=(100, 3))
    pred = stages.cumulative(z, order)
    assert np.isfinite(pred).all() and (np.diff(pred, axis=1) >= -1.0e-11).all()
    assert np.isfinite(stages.loss(z, stages.observations(ballots()), order))


def test_invalid_observations_and_outputs():
    with pytest.raises(ValueError):
        stages.observations([])
    with pytest.raises(ValueError):
        stages.observations([[1] * 30])
    with pytest.raises(ValueError):
        stages.observations([list(range(1, 12))])
    with pytest.raises(ValueError):
        stages.loss(np.ones((100, 3)), np.zeros((100, 3)), "shortlist")
    with pytest.raises(ValueError):
        stages.cumulative(np.ones((100, 3)), "unknown")
    with pytest.raises(ValueError):
        stages.cumulative(np.full((100, 3), np.nan), "shortlist")
