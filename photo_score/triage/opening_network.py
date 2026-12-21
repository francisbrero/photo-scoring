"""NumPy inference for one fit of the opening ensemble on one album.

The contrast fits change the image vectors before projection. The other
variants share the original images and can change the hidden states, add
comparisons to the gate, or mix five separate corrections at the output.
"""

from collections.abc import Mapping

import numpy as np

from photo_score.triage.coverage import _gelu, _softmax

Weights = Mapping[str, np.ndarray]
_COMPARISONS = ("own", "whole", "local", "incoming")
_CONTEXT = ("trip", "leaders", "near", "strong")
_EXPERTS = ("experts", "extra")


def transform(images: np.ndarray, similarities: np.ndarray, variant: str) -> np.ndarray:
    """Change the contrast of an album, preserving its original RMS deviation."""
    if variant == "release":
        return images.astype(np.float16, copy=False)
    if variant not in ("channel", "direction", "local", "neighbor"):
        raise ValueError(f"Unknown image transform {variant!r}")

    # Training computed contrast in double precision and stored half precision.
    centered = images.astype(np.float64)
    mean = centered.mean(axis=0)
    centered -= mean
    variance = (centered**2).mean()
    if variance == 0:
        return images.astype(np.float16)

    if variant == "channel":
        changed = centered / np.sqrt((centered**2).mean(axis=0) + 0.25 * variance)
    elif variant == "direction":
        # Work in photo coordinates to avoid a 7808 x 7808 covariance matrix.
        gram = centered @ centered.T
        values, vectors = np.linalg.eigh(gram / gram.diagonal().mean())
        scale = 1 / np.sqrt(values + 0.25)
        changed = ((vectors * scale) @ vectors.T) @ centered
    else:
        logits = similarities.mean(axis=0, dtype=np.float64) / 0.04
        np.fill_diagonal(logits, -np.inf)
        weights = _softmax(logits)
        nearby = weights @ centered
        changed = centered - nearby
        if variant == "neighbor":
            local = np.maximum(0, weights @ (centered**2) - nearby**2)
            changed /= np.sqrt(local + 0.25 * variance)

    # A neighborhood of identical copies can also cancel every deviation.
    remaining = (changed**2).mean()
    if remaining == 0:
        return images.astype(np.float16)
    changed *= np.sqrt(variance / remaining)
    return (mean + changed).astype(np.float16)


def _normalize(state: np.ndarray) -> np.ndarray:
    return state / np.sqrt(np.mean(state**2, axis=1, keepdims=True) + 0.01)


def _adapt(
    weights: Weights,
    state: np.ndarray,
    raw: np.ndarray,
    similarities: np.ndarray,
    variant: str,
) -> np.ndarray:
    """Use album or neighborhood statistics to scale and shift the hidden state."""
    logits = np.zeros((1, len(state)), dtype=np.float32)
    if variant in ("leaders", "strong"):
        direct = raw + _gelu(state) @ weights["hidden"]
        logits = direct[None, :, 1]
    if variant in ("near", "strong"):
        logits = logits + similarities.mean(axis=0) / 0.04
        np.fill_diagonal(logits, -np.inf)
    attention = _softmax(logits)
    unit = _normalize(state)
    mean = attention @ unit
    dev = np.sqrt(np.maximum(0, attention @ (unit**2) - mean**2) + 0.01)
    change = 0.5 * np.tanh(np.column_stack([mean, dev]) @ weights["context"])
    return state * (1 + change[:, :32]) + change[:, 32:]


def _comparisons(
    state: np.ndarray, similarities: np.ndarray, variant: str
) -> np.ndarray:
    """Compare each feature with alternatives and count votes to represent them."""
    n = len(state)
    x = state - state.mean(axis=0)
    x = np.clip(x / np.sqrt((x**2).mean(axis=0) + 1e-6), -3, 3)
    if variant == "own":
        return np.column_stack([x, np.maximum(x, 0)])

    if variant == "whole":
        kernel = (1 - np.eye(n, dtype=np.float32)) / (n - 1)
    else:
        logits = similarities * np.float32(1 / 0.06)
        indices = np.arange(n)
        logits[:, indices, indices] = -np.inf
        kernel = _softmax(logits)

    # Each similarity applies to eight features. Factor the incoming votes
    # into two matrix products to avoid an n x n x 32 array.
    features = x.reshape(n, 4, 8).transpose(1, 0, 2)
    strength = np.exp(2 * features)
    total = kernel @ strength
    incoming = strength * (kernel.swapaxes(-1, -2) @ (1 / total))
    if variant != "incoming":
        features = features - 0.5 * np.log(total)
    return np.column_stack(
        [v.transpose(1, 0, 2).reshape(n, 32) for v in (features, np.log1p(incoming))]
    )


def scores(
    weights: Weights,
    images: np.ndarray,
    similarities: np.ndarray,
    hints: np.ndarray,
    variant: str,
) -> np.ndarray:
    """Return one fit's raw logits for five, ten and thirty review slots.

    Supply the four cached similarity matrices and 132 standardized hints per
    photo. The contrast fits use transformed images with the release network.
    """
    if variant not in ("release", *_COMPARISONS, *_CONTEXT, *_EXPERTS):
        raise ValueError(f"Unknown opening network {variant!r}")
    n = len(images)
    if n < 2:
        raise ValueError("The opening network needs at least two photos.")
    sim = similarities.astype(np.float32, copy=False)
    fields = images.astype(np.float32, copy=False) @ weights["image"]
    fields += hints @ weights["hints"]
    fields += weights["offset"]
    raw, state = fields[:, :3], fields[:, 3:]
    if variant in _CONTEXT:
        state = _adapt(weights, state, raw, sim, variant)

    active = _gelu(state)
    direct = raw + active @ weights["hidden"]
    unit = _normalize(state)
    q, k, v = (unit @ weights["qkv"]).reshape(n, 3, 4, 8).transpose(1, 2, 0, 3)
    distances = (sim.transpose(1, 2, 0) - 1) / np.exp(weights["temperatures"])
    prior = distances @ weights["center"]
    logits = prior.transpose(2, 0, 1) + (q @ k.swapaxes(1, 2)) * np.float32(8**-0.5)
    support = active @ weights["interest"] + direct[:, 1, None] * weights["initial"]
    logits += support.T[:, None, :]
    indices = np.arange(n)
    logits[:, indices, indices] -= weights["selfcost"][:, None]
    attention = _softmax(logits)
    message = (attention @ v).transpose(1, 0, 2).reshape(n, 32)
    quality = (attention @ direct).transpose(1, 0, 2).reshape(n, 12)
    joined = np.column_stack([active, message, unit * message, quality])
    hidden = joined @ weights["gate"] + weights["bias"]
    if variant in _COMPARISONS:
        hidden += _comparisons(state, sim, variant) @ weights["comparison"]
    result = weights["base"] + direct + _gelu(hidden) @ weights["readout"]
    if variant in _EXPERTS:
        # Only the five visual reasons participate in the mixture. The last
        # three outputs estimate impact and were used only during training.
        reasons = active @ weights["why"] + weights["why_offset"]
        routes = active @ weights["routes"] + weights["route_offset"]
        mix = _softmax(reasons[:, :5])
        result += np.sum(routes.reshape(n, 5, 3) * mix[:, :, None], axis=1)
    return result
