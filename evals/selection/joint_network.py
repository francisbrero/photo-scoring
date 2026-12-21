"""Fit one member of the joint opening ensemble from training albums only."""

import math
from typing import Protocol

import mlx.core as mx
import mlx.optimizers as optim
import numpy as np

from . import fit_budget, fit_coverage_network as net
from .joint_targets import FAMILIES

_PREFERENCE = {"low": 0.1, "high": 0.4, "similar": 0.2, "equal": 0.2}


class Batches(Protocol):
    """Image and similarity stores need only materialize the selected rows."""

    @property
    def shape(self) -> tuple[int, ...]: ...

    def __len__(self) -> int: ...

    def __getitem__(self, rows: np.ndarray) -> np.ndarray: ...


def _preference(logits: mx.array, labels: mx.array, variant: str) -> mx.array:
    """Two editors judge 20 pairs per album. Ties give neither side a vote."""
    scores = mx.mean(logits, axis=-1)
    trips = mx.arange(scores.shape[0])[:, None]
    delta = (
        scores[trips, labels[:, :, 0].astype(mx.int32)]
        - scores[trips, labels[:, :, 1].astype(mx.int32)]
    )
    left, right = labels[:, :, 3], labels[:, :, 2]
    error = mx.logaddexp(delta, mx.zeros_like(delta)) * (left + right) - left * delta
    return _PREFERENCE[variant] * (mx.sum(error) / (logits.shape[0] * 40))


def _reason(logits: mx.array, labels: mx.array, variant: str) -> mx.array:
    """Classify five visual reasons and three impact grades independently."""
    value = mx.array(0.0)
    if variant in ("reason", "both", "experts"):
        costs = (
            mx.logsumexp(logits[:, :, :5], axis=-1, keepdims=True) - logits[:, :, :5]
        )
        value += mx.sum(costs * labels[:, :, :5])
    if variant in ("strength", "both", "experts"):
        costs = (
            mx.logsumexp(logits[:, :, 5:], axis=-1, keepdims=True) - logits[:, :, 5:]
        )
        value += mx.sum(costs * labels[:, :, 5:])
    # Each reviewed album contributes 24 frames. The extra control uses no labels.
    return 0.08 * value / (logits.shape[0] * 24)


def _comparisons(state: mx.array, similarities: mx.array, variant: str) -> mx.array:
    batch, size, width = state.shape
    x = state - state.mean(1, keepdims=True)
    x = mx.clip(x * mx.rsqrt((x * x).mean(1, keepdims=True) + 1e-6), -3.0, 3.0)
    if variant == "own":
        return mx.concatenate([x, mx.maximum(x, 0.0)], axis=-1)
    if variant == "whole":
        kernel = (1.0 - mx.eye(size)) / (size - 1)
    else:
        kernel = mx.softmax(similarities * (1 / 0.06) - mx.eye(size) * 1e4, axis=-1)

    # Each head compares eight features. Factor incoming votes into two products.
    features = x.reshape(batch, size, 4, 8).transpose(0, 2, 1, 3)
    strength = mx.exp(2.0 * features)
    total = kernel @ strength
    incoming = strength * (kernel.swapaxes(-1, -2) @ (1.0 / total))
    if variant != "incoming":
        features = features - 0.5 * mx.log(total)

    def flatten(values: mx.array) -> mx.array:
        return values.transpose(0, 2, 1, 3).reshape(batch, size, width)

    return mx.concatenate([flatten(features), flatten(mx.log1p(incoming))], axis=2)


def _adapt(
    state: mx.array, score: mx.array, sim: mx.array, context: mx.array, variant: str
) -> mx.array:
    batch, size = score.shape
    unit = state * mx.rsqrt(mx.mean(state**2, axis=-1, keepdims=True) + 0.01)
    if variant in ("leaders", "strong"):
        logits = score[:, None, :]
    else:
        logits = mx.zeros((batch, 1, size))
    if variant in ("near", "strong"):
        logits = logits + mx.mean(sim, axis=1) / 0.04 - mx.eye(size)[None] * 1e4
    attention = mx.softmax(logits, axis=-1)
    mean = attention @ unit
    dev = mx.sqrt(mx.maximum(attention @ (unit**2) - mean**2, 0.0) + 0.01)
    change = 0.5 * mx.tanh(mx.concatenate([mean, dev], axis=-1) @ context)
    return state * (1.0 + change[:, :, :32]) + change[:, :, 32:]


def _scores(
    w: net.Parameters,
    images: mx.array,
    similarities: mx.array,
    hints: mx.array,
    variant: str,
) -> tuple[mx.array, mx.array | None]:
    """Keep the original attention arithmetic between the three optional branches."""
    batch, size = images.shape[:2]
    fields = images @ w["image"] + hints @ w["hints"] + w["offset"]
    raw, state = fields[:, :, :3], fields[:, :, 3:]
    if "context" in w:
        score = (raw + net._gelu(state) @ w["hidden"])[:, :, 1]
        state = _adapt(state, score, similarities, w["context"], variant)

    active = net._gelu(state)
    direct = raw + active @ w["hidden"]
    unit = state * mx.rsqrt(mx.mean(state**2, axis=-1, keepdims=True) + 0.01)
    qkv = (unit @ w["qkv"]).reshape(batch, size, 3, 4, 8).transpose(2, 0, 3, 1, 4)
    q, k, v = qkv[0], qkv[1], qkv[2]
    learned = q @ k.transpose(0, 1, 3, 2) * math.sqrt(1 / 8)
    logits = (similarities - 1.0) / mx.exp(w["temperatures"])[None, :, None, None]
    prior = (logits.transpose(0, 2, 3, 1) @ w["center"]).transpose(0, 3, 1, 2)
    support = active @ w["interest"] + direct[:, :, 1, None] * w["initial"]
    attention = mx.softmax(
        prior
        + learned
        + support.transpose(0, 2, 1)[:, :, None, :]
        - mx.eye(size)[None, None] * w["selfcost"][None, :, None, None],
        axis=-1,
    )
    message = (attention @ v).transpose(0, 2, 1, 3).reshape(batch, size, 32)
    quality = (
        (attention @ direct[:, None]).transpose(0, 2, 1, 3).reshape(batch, size, 12)
    )
    combined = mx.concatenate([active, message, unit * message, quality], axis=-1)
    hidden = combined @ w["gate"] + w["bias"]
    if "comparison" in w:
        hidden = hidden + _comparisons(state, similarities, variant) @ w["comparison"]
    correction = net._gelu(hidden) @ w["readout"]
    result = w["base"] + direct + correction
    if "why" not in w:
        return result, None

    reasons = active @ w["why"] + w["why_offset"]
    if "routes" in w:
        mix = mx.softmax(reasons[:, :, :5], axis=-1)
        routes = active @ w["routes"] + w["route_offset"]
        result = result + mx.sum(
            routes.reshape(batch, size, 5, 3) * mix[:, :, :, None], axis=2
        )
    return result, reasons


def _initialize(
    rng: np.random.Generator, images: int, hints: int, family: str, variant: str
) -> net.Parameters:
    # All extra parameters start at zero, preserving the original RNG sequence.
    w = net._initialize(rng, images, hints)
    if family == "represent":
        w["comparison"] = mx.zeros((64, 32))
    elif family == "context":
        w["context"] = mx.zeros((64, 64))
    elif family == "reason":
        w["why"] = mx.zeros((32, 8))
        w["why_offset"] = mx.zeros(8)
        if variant in ("experts", "extra"):
            w["routes"] = mx.zeros((32, 15))
            w["route_offset"] = mx.zeros(15)
    return w


def train(
    x: Batches,
    s: Batches,
    h: np.ndarray,
    y: np.ndarray,
    seed: int,
    *,
    family: str,
    variant: str,
    auxiliary: np.ndarray | None = None,
) -> dict[str, np.ndarray]:
    """Fit on CPU with preselected images, four similarities, hints and votes.

    The caller supplies already transformed contrast images, 132 standardized
    hints and the appropriate three vote fractions per photo. Preference rows
    hold zero-based left and right IDs then right and left vote counts. Reason
    rows hold five reason and three grade fractions.
    """
    if variant not in FAMILIES.get(family, ()):
        raise ValueError(f"Unknown joint opening fit {family!r}, {variant!r}.")
    if (
        not len(x)
        or len(x.shape) != 3
        or s.shape != (len(x), 4, x.shape[1], x.shape[1])
        or h.ndim != 3
        or h.shape[:2] != x.shape[:2]
        or y.shape != (*x.shape[:2], 3)
    ):
        raise ValueError("Expected aligned training albums, hints and three votes.")
    shapes = {"preference": (len(x), 20, 4), "reason": (*x.shape[:2], 8)}
    if (None if auxiliary is None else auxiliary.shape) != shapes.get(family):
        raise ValueError(f"Invalid auxiliary labels for {family!r}.")

    with mx.stream(mx.cpu):
        if family in ("release", "votes", "support", "budget", "contrast"):
            extra = fit_budget.objective(variant) if family == "budget" else None
            return net._train(x, s, h, y, seed, extra_loss=extra)

        rng = np.random.default_rng(seed)
        w = _initialize(rng, x.shape[-1], h.shape[-1], family, variant)
        mx.eval(w)
        optimizer = optim.AdamW(0.0013, weight_decay=0.12)
        weights = mx.array([0.32, 0.42, 0.26])

        def loss(w, images, similarities, hints, votes, labels):
            if family == "preference":
                logits = net.scores(w, images, similarities, hints)
            else:
                logits, reasons = _scores(w, images, similarities, hints, variant)
            error = mx.logaddexp(logits, mx.zeros_like(logits)) - votes * logits
            value = mx.mean(mx.sum(error * weights, axis=-1))
            if family == "preference":
                value = value + _preference(logits, labels, variant)
            elif family == "reason":
                value = value + _reason(reasons, labels, variant)
            return value

        step = mx.value_and_grad(loss)
        for _ in range(net._EPOCHS):
            order = rng.permutation(np.arange(len(x)))
            for start in range(0, len(order), net._BATCH):
                rows = order[start : start + net._BATCH]
                value, gradients = step(
                    w,
                    net._drop(rng, x[rows], 0.42),
                    mx.array(s[rows].astype(np.float32)),
                    net._drop(rng, h[rows], 0.20),
                    mx.array(y[rows]),
                    None if auxiliary is None else mx.array(auxiliary[rows]),
                )
                w = optimizer.apply_gradients(gradients, w)
                mx.eval(value, w, optimizer.state)
        return {k: np.asarray(v) for k, v in w.items()}
