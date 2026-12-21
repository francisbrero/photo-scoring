from itertools import permutations

import numpy as np
import pytest

from evals.selection.changed_areas import (
    RULES,
    Alignment,
    align,
    assignment,
    match,
    similarities,
    summaries,
)

pytest.importorskip("scipy")


def _trial(n=8, m=5):
    x = np.random.default_rng(591).normal(size=(n, m, 16))
    return x / np.linalg.norm(x, axis=2, keepdims=True)


def test_optima_even_when_two_cells_have_the_same_best_match():
    x = np.array([[[1.0, 0.9, 0.1], [0.9, 0.0, 0.1], [0.0, 0.1, 0.8]], np.ones((3, 3))])
    selected = assignment(x)
    assert selected[0].tolist() == [1, 0, 2]
    for matrix, ids in zip(x, selected):
        assert sorted(ids) == [0, 1, 2]
        best = max(
            sum(matrix[i, j] for i, j in enumerate(p)) for p in permutations(range(3))
        )
        assert matrix[np.arange(3), ids].sum() == pytest.approx(best)


def test_every_pair_is_optimal_and_the_opposite_permutation_is_the_inverse():
    x = _trial()
    expected = x.copy()
    gram = similarities(x)
    p = match(gram, 7)
    centered = x - x.mean((0, 1))
    for i, ns in enumerate(p.neighbors):
        assert set(ns) == set(range(8)) - {i}
        for h, j in enumerate(ns):
            a = p.permutations[i, h]
            b = p.permutations[j, list(p.neighbors[j]).index(i)]
            np.testing.assert_array_equal(b[a], np.arange(5))
            v = centered[i] / np.linalg.norm(centered[i], axis=1, keepdims=True)
            w = centered[j] / np.linalg.norm(centered[j], axis=1, keepdims=True)
            scores = v @ w.T
            np.testing.assert_allclose(scores, p.cosines[i, h], atol=1.0e-12)
            val = max(
                scores[np.arange(5), list(q)].mean() for q in permutations(range(5))
            )
            assert val == pytest.approx(p.pair_scores[i, j])
    np.testing.assert_array_equal(expected, x)


@pytest.mark.parametrize("rule", RULES)
def test_means_and_contrasts_agree_with_scalar_calculation(rule):
    x = _trial()
    p = match(similarities(x))
    w = align(p, rule)
    summary = summaries(x, p.neighbors, w)
    for i, neighbors in enumerate(p.neighbors):
        records = []
        for h, j in enumerate(neighbors):
            loc = w.partner[i, h]
            if rule == "position":
                assert loc.tolist() == list(range(5))
            if rule == "closest":
                np.testing.assert_equal(loc, p.cosines[i, h].argmax(axis=1))
            scores = np.array([p.cosines[i, h, t, q] for t, q in enumerate(loc)])
            weights = np.exp(-scores / 0.08)
            np.testing.assert_allclose(weights / weights.sum(), w.area[i, h])
            diff = x[i] - x[j, loc]
            a = np.average(x[i], weights=weights, axis=0)
            b = np.average(diff, weights=weights, axis=0)
            records.append([np.exp(scores.mean() / 0.08), a, b, diff.mean(axis=0)])
        rw = np.array([r[0] for r in records])
        np.testing.assert_allclose(rw / rw.sum(), w.frame[i])
        for h, name in enumerate(("area", "difference", "plain"), 1):
            np.testing.assert_allclose(
                summary[name][i],
                np.average([r[h] for r in records], weights=rw, axis=0),
                atol=1.0e-12,
            )
    np.testing.assert_allclose(
        summary["contrast"], summary["difference"] - summary["plain"]
    )


@pytest.mark.parametrize("rule", RULES)
def test_permuting_photos_and_cells_preserves_summaries(rule):
    def evaluate(x):
        p = match(similarities(x))
        return summaries(x, p.neighbors, align(p, rule))

    x = _trial()
    a = evaluate(x)
    order = [3, 1, 7, 5, 4, 0, 2, 6]
    b = evaluate(x[order][:, [4, 1, 3, 2, 0]])
    for k in a:
        np.testing.assert_allclose(a[k][order], b[k], atol=1.0e-12)


def test_identical_regions_use_distinct_neighbors_in_digest_order():
    x = np.ones((7, 3, 5))
    p = match(similarities(x))
    assert p.neighbors[2].tolist() == [0, 1, 3, 4]
    for rule in RULES:
        w = align(p, rule)
        s = summaries(x, p.neighbors, w)
        np.testing.assert_allclose(s["area"], x[:, 0])
        for name in ("difference", "contrast", "plain"):
            np.testing.assert_allclose(s[name], 0.0, atol=1.0e-12)


def test_refuse_asymmetric_or_undefined_comparisons():
    x = _trial()
    g = similarities(x)
    p = match(g)
    g[1, 0, 2, 3] = 99.0
    with pytest.raises(ValueError):
        match(g)
    with pytest.raises(ValueError):
        match(similarities(x), len(x))
    with pytest.raises(ValueError):
        assignment(np.ones((2, 2, 3)))
    with pytest.raises(ValueError):
        assignment(np.full((3, 2, 2), np.nan))
    with pytest.raises(ValueError):
        align(p, "other")
    with pytest.raises(ValueError):
        similarities(x * np.nan)
    w = align(p, "assigned")
    with pytest.raises(ValueError):
        summaries(x, p.neighbors, Alignment(w.partner, w.frame * 2, w.area))
    with pytest.raises(ValueError):
        summaries(x, p.neighbors, Alignment(w.partner - 6, w.frame, w.area))
