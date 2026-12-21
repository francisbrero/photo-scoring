"""Check scene allocation on synthetic albums with known set probabilities."""

from dataclasses import replace
from itertools import combinations
from math import comb

import numpy as np
import pytest

pytest.importorskip("scipy")

from scipy.special import logsumexp, softmax

from evals.selection import scene_tree as st


def _album(n):
    rng = np.random.default_rng(180 + n)
    images = rng.normal(size=(n, 6))
    images /= np.linalg.norm(images, axis=1, keepdims=True)
    hints = rng.normal(size=(n, 3))
    hints[:, 1] = 2
    return rng.normal(size=n), images @ images.T, hints


def _edits(n, k):
    return np.array(list(combinations(range(n), k)))


def _indicator(edits, n):
    selected = np.zeros((len(edits), n))
    selected[np.arange(len(edits))[:, None], edits] = 1
    return selected


@pytest.mark.parametrize("n,k", [(1, 1), (6, 1), (8, 3), (9, 5), (11, 10), (6, 6)])
def test_unadjusted_matches_every_fixed_size_set(n, k):
    strength, sim, _ = _album(n)
    tree = st.build(strength, sim, k)
    edits = _edits(n, k)
    scores = strength[edits].sum(1)
    expected = scores - logsumexp(scores)
    np.testing.assert_allclose(st.log_probability(tree, edits), expected, atol=1e-13)
    np.testing.assert_allclose(
        st.marginals(tree), softmax(scores) @ _indicator(edits, n), atol=1e-13
    )
    possible = np.arange(k + 1) <= tree.sizes[n:, None]
    np.testing.assert_allclose(st.conditionals(tree).sum(2), possible, atol=1e-14)


def test_average_linkage_and_child_features():
    s, sim, hints = _album(12)
    tree = st.build(s, sim, 5, hints=hints)
    groups = {i: [i] for i in range(len(s))}
    centered = s - s.mean()
    h = np.clip((hints - hints.mean(0)) / np.maximum(hints.std(0), 1e-6), -4, 4)

    def cross(a, b):
        return sim[np.ix_(groups[a], groups[b])].mean()

    for parent, (left, right) in enumerate(tree.children, len(s)):
        assert cross(left, right) == pytest.approx(
            max(cross(a, b) for a, b in combinations(groups, 2))
        )
        for node, sibling in [(left, right), (right, left)]:
            ids = sorted(groups[node], key=s.__getitem__, reverse=True)
            peak = ids[0]
            local = centered[ids]
            m = len(ids)
            inside = np.array([sim[i, j] for i, j in combinations(ids, 2)])
            expected = [
                np.log(m),
                inside.mean() if m > 1 else 1,
                1 - cross(node, sibling),
                local.mean(),
                local.std(),
                local[0],
                local[0] - local[1] if m > 1 else 0,
                logsumexp(local) - np.log(m),
                sim[peak, ids[1:]].mean() if m > 1 else 1,
                sim[peak, groups[sibling]].mean(),
            ]
            np.testing.assert_allclose(tree.first[node, :10], expected, atol=1e-14)
            np.testing.assert_allclose(
                tree.first[node, 10:], softmax(local) @ h[ids], atol=1e-14
            )
            np.testing.assert_allclose(
                tree.extra[node, 10:], h[ids].mean(0), atol=1e-14
            )
            for j in range(min(m, tree.k) + 1):
                mass = [sum(x) for x in combinations(local, j)]
                assert tree.log_esp[node, j] == pytest.approx(logsumexp(mass))
                assert tree.top_sum[node, j] == pytest.approx(local[:j].sum())
                assert tree.log_combinations[node, j] == pytest.approx(
                    np.log(comb(m, j))
                )
        groups[parent] = groups.pop(left) + groups.pop(right)
        assert sorted(groups[parent]) == np.flatnonzero(tree.members[parent]).tolist()


def _random_model(tree, hidden):
    rng = np.random.default_rng(441)
    d = 2 * tree.first.shape[1] + 8
    return st.Model(
        rng.normal(0, 0.1, d + (d + 2) * hidden),
        rng.normal(size=d),
        rng.uniform(0.3, 1.5, d),
        hidden,
        0,
        True,
    )


def test_each_split_against_direct_scores():
    s, sim, h = _album(9)
    tree = st.build(s, sim, 5, hints=h)
    model = _random_model(tree, 3)
    p = model.parameters
    d = len(model.mean)
    w = p[d : d + 3 * d].reshape(d, 3)
    table = st.conditionals(tree, model)

    def child(v, j, load):
        size = tree.sizes[v]
        top = tree.top_sum[v, j]
        return np.concatenate(
            [
                tree.first[v] if j else np.zeros_like(tree.first[v]),
                tree.extra[v] * max(j - 1, 0),
                [
                    int(j > 0),
                    comb(j, 2),
                    comb(j, 2) / size,
                    np.log(comb(size, j)),
                    tree.log_esp[v, j],
                    top,
                    load if j else 0,
                    load * top,
                ],
            ]
        )

    for i, (left, right) in enumerate(tree.children):
        n = tree.sizes[left] + tree.sizes[right]
        for c in range(min(n, tree.k) + 1):
            possible = range(
                max(c - tree.sizes[right], 0), min(c, tree.sizes[left]) + 1
            )
            choices = np.array(
                [child(left, a, c / n) + child(right, c - a, c / n) for a in possible]
            )
            z = (choices - choices.mean(0) - model.mean) / model.scale
            scores = []
            for a, vector in zip(possible, z, strict=True):
                bias = tree.log_esp[left, a] + tree.log_esp[right, c - a]
                hidden = np.tanh(w.T @ vector + p[-6:-3])
                scores.append(bias + p[:d] @ vector + p[-3:] @ hidden)
            expected = np.zeros(tree.k + 1)
            expected[list(possible)] = softmax(scores)
            np.testing.assert_allclose(table[i, c], expected, atol=1e-13, rtol=0)


@pytest.mark.parametrize("hidden", [0, 4])
def test_adjusted_split_product_and_marginals_by_enumeration(hidden):
    s, sim, h = _album(9)
    tree = st.build(s, sim, 5, hints=h)
    model = _random_model(tree, hidden)
    edits = _edits(tree.n, tree.k)
    selected = _indicator(edits, tree.n)
    table = st.conditionals(tree, model)
    probability = np.ones(len(edits))
    for i, (left, right) in enumerate(tree.children):
        a = selected[:, tree.members[left]].sum(1).astype(int)
        b = selected[:, tree.members[right]].sum(1).astype(int)
        probability *= table[i, a + b, a]
    assert probability.sum() == pytest.approx(1, abs=1e-13)
    np.testing.assert_allclose(
        st.log_probability(tree, edits, model), np.log(probability), atol=1e-13
    )
    np.testing.assert_allclose(
        st.marginals(tree, model), probability @ selected, atol=1e-13
    )

    # Reverse both branches at every node, including splits with just one outcome.
    flipped = replace(tree, children=tree.children[:, ::-1])
    np.testing.assert_allclose(
        st.marginals(flipped, model), st.marginals(tree, model), atol=1e-13
    )
    neutral = replace(model, parameters=model.parameters * 0)
    np.testing.assert_allclose(
        st.marginals(tree, neutral), st.marginals(tree), atol=1e-14
    )


@pytest.mark.parametrize("ties", [False, True])
def test_permutations_strength_shift_and_edit_order(ties):
    s, sim, h = _album(14)
    if ties:
        sim = np.eye(len(s))
        s = np.round(s)
    p = np.random.default_rng(731).permutation(len(s))
    keys = np.array([f"digest-{i:02}" for i in range(len(s))])
    tree = st.build(s, sim, 5, hints=h)
    shuffled = st.build(
        s[p] + 50, sim[np.ix_(p, p)], 5, hints=h[p], tie_break=keys[p] if ties else None
    )
    model = _random_model(tree, 3)
    edits = np.stack([p[:5], p[-5:]])
    np.testing.assert_allclose(
        st.marginals(shuffled, model), st.marginals(tree, model)[p], atol=1e-12
    )
    np.testing.assert_allclose(
        st.log_probability(shuffled, np.argsort(p)[edits[:, ::-1]], model),
        st.log_probability(tree, edits, model),
        atol=1e-12,
    )


@pytest.mark.parametrize("k", [5, 10])
def test_album_scale_and_extreme_weights(k):
    _, sim, _ = _album(100)
    uniform = st.build(np.ones(100), sim, k)
    np.testing.assert_allclose(st.marginals(uniform), k / 100, atol=1e-13)
    tree = st.build(np.arange(100) * 1000, sim, k)
    np.testing.assert_allclose(
        st.marginals(tree), np.arange(100) >= 100 - k, atol=1e-12
    )
    assert np.isfinite(st.log_probability(tree, np.arange(k)[None])).all()


@pytest.mark.parametrize("hidden", [0, 3])
def test_stacked_rows_and_analytic_gradient(hidden):
    batches = []
    expected = 0.0
    for n in (7, 11, 12):
        s, sim, h = _album(n)
        tree = st.build(s, sim, 4, hints=h)
        edits = _edits(n, 4)[[0, -1]]
        part = st.rows(tree, edits)
        assert len(part.start) == sum(
            tree.members[n:, edit].any(1).sum() for edit in edits
        )
        batches.append(part)
        expected -= st.log_probability(tree, edits).sum()
    data = st.stack(iter(batches))
    group = st._groups(data)
    assert np.array_equal(group[data.chosen], np.arange(len(data.start)))
    params = _random_model(tree, hidden).parameters

    def evaluate(p):
        return st._objective(p, data, group, 2.0, hidden)

    assert evaluate(params * 0)[0] == pytest.approx(expected)
    _, gradient = evaluate(params)
    step = 1e-5
    actual = [
        (evaluate(params + dx)[0] - evaluate(params - dx)[0]) / (2 * step)
        for dx in step * np.eye(len(params))
    ]
    np.testing.assert_allclose(gradient, actual, atol=2e-8, rtol=1e-8)


@pytest.mark.parametrize("hidden", [0, 3])
def test_fit_learns_to_share_slots_across_two_scenes(hidden):
    # Every edit contains one from each scene. Uniform strengths alone allocate
    # more than half of the two places to the larger scene.
    scene = np.array([0, 0, 0, 1, 1])
    tree = st.build(np.zeros(5), np.equal.outer(scene, scene), 2)
    edits = np.array([[i, j] for i in range(3) for j in (3, 4)])
    data = st.rows(tree, edits)
    model = st.fit(data, 0.5, hidden=hidden)
    assert model.converged
    assert (
        st.log_probability(tree, edits, model).sum()
        > st.log_probability(tree, edits).sum()
    )
    assert st.marginals(tree, model)[3:].sum() > 0.95
    again = st.fit(data, 0.5, hidden=hidden)
    np.testing.assert_allclose(model.parameters, again.parameters, atol=0)


def test_invalid_inputs():
    s, sim, h = _album(7)
    for invalid in (
        dict(k=0),
        dict(k=8),
        dict(k=2, hints=h[:-1]),
        dict(k=2, tie_break=np.zeros(7)),
    ):
        with pytest.raises(ValueError):
            st.build(s, sim, **invalid)
    for bad in (sim[:-1], np.tril(sim), sim * 2, sim * np.nan):
        with pytest.raises(ValueError):
            st.build(s, bad, 2)
    tree = st.build(s, sim, 2)
    for edit in ([[1, 1]], [[-1, 0]], [[0, 7]], [[1, 2, 3]], [[0.0, 1.0]]):
        with pytest.raises(ValueError):
            st.rows(tree, edit)
    data = st.rows(tree, [[0, 1]])
    with pytest.raises(ValueError):
        st.fit(data, penalty=-1)
    with pytest.raises(ValueError):
        st.marginals(tree, _random_model(st.build(s, sim, 2, hints=h), 0))
