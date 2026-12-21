import numpy as np
import pytest
from evals.selection import rank_fusion as fusion


def z(a):
    x = np.array(a, dtype=float)
    return (x - x.mean(-1, keepdims=True)) / x.std(-1, keepdims=True)


def test_ties_share_the_rank_and_the_original_spacing():
    x = np.array([[[4, 2, 2, 1], [9, 9, 0, 0]]])
    np.testing.assert_array_equal(
        fusion.positions(x), [[[1, 2.5, 2.5, 4], [1.5, 1.5, 3.5, 3.5]]]
    )
    ref = np.array([[7, 14, 30, 4], [-1, 11, 0, 5]])
    rows = fusion.combine(x, ref)
    for k, row in rows.items():
        if k.endswith("spacing"):
            np.testing.assert_allclose(
                row, z([[30, 10.5, 10.5, 4], [8, 8, -0.5, -0.5]])
            )


def test_a_large_margin_alone_does_not_decide_the_ranking():
    v = np.array([[300.0, 1, 2, 0], [1.0, 4, 2, 0], [0.0, 3, 1, -1]])
    x = np.stack([v, v], axis=1)
    original = x.mean(0)
    assert original[0].argmax() == 0
    scores = fusion.combine(x, original)
    assert len(scores) == 8
    for row in scores.values():
        np.testing.assert_array_equal(row.argmax(1), [1, 1])
    rank = np.array([[1, 3, 2, 4], [3, 1, 2, 4], [3, 1, 2, 4]])
    for method, ks in [("rrf", (60, 60)), ("slots", (5, 30))]:
        for i, k in enumerate(ks):
            np.testing.assert_allclose(
                scores[method + "-standard"][i], z((1 / (k + rank)).mean(0))
            )
    np.testing.assert_allclose(scores["mean-standard"][0], z(-rank.mean(0)))
    np.testing.assert_allclose(
        scores["median-standard"][0], z(-np.median(rank, axis=0))
    )


def test_order_is_the_only_input_from_the_other_models():
    rng = np.random.default_rng(16)
    x = rng.integers(-2, 3, (9, 2, 17)).astype(float)
    ref = rng.normal(size=(2, 17))
    perm = rng.permutation(17)
    y = np.exp(x * rng.uniform(0.1, 2, (9, 2, 1)))
    actual = fusion.combine(y[::-1][:, :, perm], ref[:, perm])
    for key, v in fusion.combine(x, ref).items():
        np.testing.assert_allclose(actual[key], v[:, perm], atol=2.0e-14)
    for v in fusion.combine(x * 0.0, ref).values():
        np.testing.assert_equal(v, 0.0)


def test_matching_order_and_spacing_recover_the_original_network():
    x = np.random.default_rng(14).normal(size=(2, 100))
    for k, v in fusion.combine(np.stack([x, 3 * x, x + 5]), x).items():
        if k.endswith("spacing"):
            np.testing.assert_allclose(v, z(x), atol=2.0e-14)
    with pytest.raises(ValueError):
        fusion.positions(x)
    with pytest.raises(ValueError):
        fusion.combine(np.stack([x, x]), x[:1])
    with pytest.raises(ValueError):
        fusion.combine(x[None] * np.nan, x)
