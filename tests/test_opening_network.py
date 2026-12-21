"""Check the opening fits using synthetic features and weights alone."""

import numpy as np
import pytest

from photo_score.triage import coverage, opening_network

TRANSFORMS = ("release", "channel", "direction", "local", "neighbor")
COMPARISONS = ("own", "whole", "local", "incoming")
CONTEXT = ("trip", "leaders", "near", "strong")
EXPERTS = ("experts", "extra")


@pytest.mark.parametrize("n", [2, 11])
def test_contrast_against_feature_space_and_explicit_neighbors(n):
    rng = np.random.default_rng(42)
    images = rng.normal(size=(n, 6)).astype(np.float16)
    images[:, 0] = 0.125
    sim = rng.random((4, n, n)).astype(np.float16)
    x = images.astype(float)
    mean = x.mean(axis=0)
    centered = x - mean
    size = np.linalg.norm(centered)
    floor = x.var(axis=0).mean() / 4
    # Compute the inverse square root in feature space on this small example.
    gram = centered.T @ centered / (size**2 / n)
    values, vectors = np.linalg.eigh(gram + 0.25 * np.eye(x.shape[1]))
    direction = (centered @ vectors / np.sqrt(values)) @ vectors.T
    local, neighbor = [], []
    for i, photo in enumerate(x):
        other = np.arange(n) != i
        weight = np.exp(25 * sim[:, i, other].astype(float).mean(axis=0))
        avg = np.average(x[other], axis=0, weights=weight)
        var = np.average((x[other] - avg) ** 2, axis=0, weights=weight)
        local.append(photo - avg)
        neighbor.append((photo - avg) / np.sqrt(var + floor))
    for variant, changed in (
        ("release", centered),
        ("channel", centered / np.sqrt(x.var(axis=0) + floor)),
        ("direction", direction),
        ("local", np.stack(local)),
        ("neighbor", np.stack(neighbor)),
    ):
        expected = mean + changed * (size / np.linalg.norm(changed))
        actual = opening_network.transform(images, sim, variant)
        assert actual.dtype == np.float16
        np.testing.assert_array_equal(actual, expected.astype(np.float16))


def test_constant_album_and_identical_neighborhoods_stay_finite():
    images = np.full((4, 7), 0.1, dtype=np.float16)
    sim = np.ones((4, 4, 4), dtype=np.float16)
    for variant in TRANSFORMS:
        np.testing.assert_array_equal(
            opening_network.transform(images, sim, variant), images
        )
    images[2:] *= -1
    sim[:, :2, 2:] = sim[:, 2:, :2] = -1
    for variant in ("local", "neighbor"):
        np.testing.assert_array_equal(
            opening_network.transform(images, sim, variant), images
        )


@pytest.fixture(scope="module")
def album():
    n = 7
    rng = np.random.default_rng(18)
    shapes = coverage._NETWORK | {
        "comparison": (64, 32),
        "context": (64, 64),
        "why": (32, 8),
        "why_offset": (8,),
        "routes": (32, 15),
        "route_offset": (15,),
    }
    w = {
        k: 0.1 * rng.standard_normal(shape, dtype=np.float32)
        for k, shape in shapes.items()
    }
    views = [
        coverage._unit(rng.standard_normal((n, 16), dtype=np.float32)) for _ in range(4)
    ]
    images = (rng.standard_normal((n, 7808)) / 88).astype(np.float16)
    sim = np.stack([v @ v.T for v in views]).astype(np.float16)
    hints = rng.standard_normal((n, 132), dtype=np.float32)
    fields = images.astype(np.float32) @ w["image"] + hints @ w["hints"] + w["offset"]
    for value in (images, sim, hints, *w.values()):
        value.flags.writeable = False
    return w, images, sim, hints, views, fields


@pytest.mark.parametrize("variant", ["release", *CONTEXT])
def test_shared_attention_with_album_or_neighborhood_context(album, variant):
    w, images, sim, hints, views, fields = album
    expected_fields = fields.copy()
    if variant != "release":
        state = fields[:, 3:].astype(float)
        unit = state / np.sqrt((state**2).mean(axis=1, keepdims=True) + 0.01)
        direct = fields[:, :3] + coverage._gelu(state) @ w["hidden"]
        for i, row in enumerate(state):
            weight = np.ones(len(state))
            if variant in ("leaders", "strong"):
                weight *= np.exp(direct[:, 1])
            if variant in ("near", "strong"):
                weight *= np.exp(25 * sim[:, i].astype(float).mean(axis=0))
                weight[i] = 0
            mean = np.average(unit, axis=0, weights=weight)
            var = np.average((unit - mean) ** 2, axis=0, weights=weight)
            context = np.concatenate([mean, np.sqrt(var + 0.01)])
            scale, shift = np.split(0.5 * np.tanh(context @ w["context"]), 2)
            expected_fields[i, 3:] = row * (1 + scale) + shift
    expected = coverage._attention(w, expected_fields, views, None)
    actual = opening_network.scores(w, images, sim, hints, variant)
    np.testing.assert_allclose(actual, expected, atol=2e-6)


@pytest.mark.parametrize("variant", COMPARISONS)
def test_comparison_gate_against_explicit_feature_votes(album, variant):
    w, images, sim, hints, _, fields = album
    # Isolate the extra comparison term at the gate.
    w = w | {"gate": np.zeros_like(w["gate"])}
    state = fields[:, 3:].astype(float)
    x = np.clip((state - state.mean(0)) / np.sqrt(state.var(0) + 1e-6), -3, 3)
    if variant == "own":
        comparison = np.column_stack([x, np.maximum(x, 0)])
    else:
        affinity = np.ones_like(sim, dtype=float)
        if variant != "whole":
            affinity = np.exp(sim.astype(float) / 0.06)
        for head in affinity:
            np.fill_diagonal(head, 0)
        affinity /= affinity.sum(axis=2, keepdims=True)
        votes = np.repeat(affinity.transpose(1, 2, 0), 8, axis=2) * np.exp(2 * x)
        total = votes.sum(axis=1)
        incoming = (votes / total[:, None, :]).sum(axis=0)
        delta = x if variant == "incoming" else x - 0.5 * np.log(total)
        comparison = np.column_stack([delta, np.log1p(incoming)])
    direct = fields[:, :3] + coverage._gelu(state) @ w["hidden"]
    gate = w["bias"] + comparison @ w["comparison"]
    expected = w["base"] + direct + coverage._gelu(gate) @ w["readout"]
    actual = opening_network.scores(w, images, sim, hints, variant)
    np.testing.assert_allclose(actual, expected, atol=2e-6)


@pytest.mark.parametrize("variant", EXPERTS)
def test_experts_mix_five_routes_and_ignore_impact_logits(album, variant):
    w, images, sim, hints, views, fields = album
    w = w | {"why_offset": w["why_offset"].copy()}
    w["why_offset"][5:] = 100
    expected = coverage._attention(w, fields, views, None)
    for i, active in enumerate(coverage._gelu(fields[:, 3:])):
        reasons = active @ w["why"] + w["why_offset"]
        delta = active @ w["routes"] + w["route_offset"]
        expected[i] += np.average(
            delta.reshape(5, 3), weights=np.exp(reasons[:5]), axis=0
        )
    actual = opening_network.scores(w, images, sim, hints, variant)
    np.testing.assert_allclose(actual, expected, atol=2e-6)


@pytest.mark.parametrize("variant", ["release", *CONTEXT, *COMPARISONS, *EXPERTS])
def test_raw_scores_follow_photo_order_and_handle_identical_pairs(album, variant):
    w, images, sim, hints, _, _ = album
    raw = opening_network.scores(w, images, sim, hints, variant)
    assert raw.dtype == np.float32 and raw.shape == (len(images), 3)
    for order in ([5, 1, 4, 0, 3, 2, 6], [0, 0]):
        actual = opening_network.scores(
            w, images[order], sim[:, order][:, :, order], hints[order], variant
        )
        assert np.isfinite(actual).all()
        if len(order) == 2:
            # The self penalty swaps columns, changing the float32 reduction order.
            np.testing.assert_allclose(actual[0], actual[1], atol=2e-6)
        else:
            np.testing.assert_allclose(actual, raw[order], atol=2e-6)


def test_unknown_variants_and_singleton_rejected(album):
    w, images, sim, hints, _, _ = album
    with pytest.raises(ValueError, match="transform"):
        opening_network.transform(images, sim, "trip")
    with pytest.raises(ValueError, match="network"):
        opening_network.scores(w, images, sim, hints, "channel")
    with pytest.raises(ValueError, match="two photos"):
        opening_network.scores(w, images[:1], sim[:, :1, :1], hints[:1], "whole")
