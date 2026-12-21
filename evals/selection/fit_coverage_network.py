"""Train the three scene comparison networks with deterministic CPU batches."""

import math
from collections.abc import Callable

import mlx.core as mx
import mlx.optimizers as optim
import numpy as np

from photo_score.triage import coverage

_SEEDS = (12, 280, 111)
_BATCH = 10
_EPOCHS = 22
Parameters = dict[str, mx.array]


def _initialize(rng: np.random.Generator, images: int, hints: int) -> Parameters:
    """Preserve the order of the draws for each projection."""

    def normal(n: int, m: int, scale: float) -> mx.array:
        sample = rng.standard_normal((n, m), dtype=np.float32)
        return mx.array(sample * np.float32(scale / math.sqrt(n)))

    return {
        "image": mx.array(rng.standard_normal((images, 35), dtype=np.float32) * 0.32),
        "hints": normal(hints, 35, 0.3),
        "offset": mx.zeros(35),
        "qkv": normal(32, 96, 0.47),
        "center": normal(4, 4, 0.02) + mx.eye(4),
        "temperatures": mx.array([-3.0, -3.3, -2.5, -4.0]),
        "selfcost": mx.array([6.0, 5.0, 4.0, 6.0]),
        "interest": normal(32, 4, 0.24),
        "initial": mx.array([0.5, 1.0, 0.75, 0.8]),
        "gate": normal(108, 32, 0.42),
        "bias": mx.zeros(32),
        "readout": normal(32, 3, 0.3),
        "hidden": normal(32, 3, 0.34),
        "base": mx.array([-2.94, -2.2, -0.8473]),
    }


def _gelu(x: mx.array) -> mx.array:
    return x * mx.sigmoid(1.7 * x)


def scores(
    w: Parameters, images: mx.array, similarities: mx.array, hints: mx.array
) -> mx.array:
    """Predict membership at each of five, ten and thirty review slots."""
    batch, size = images.shape[:2]
    fields = images @ w["image"] + hints @ w["hints"] + w["offset"]
    raw, state = fields[:, :, :3], fields[:, :, 3:]
    active = _gelu(state)
    direct = raw + active @ w["hidden"]
    unit = state * mx.rsqrt(mx.mean(state**2, axis=-1, keepdims=True) + 0.01)
    qkv = (unit @ w["qkv"]).reshape(batch, size, 3, 4, 8).transpose(2, 0, 3, 1, 4)
    q, k, v = qkv[0], qkv[1], qkv[2]
    learned = q @ k.transpose(0, 1, 3, 2) * math.sqrt(1 / 8)

    # The four similarity matrices provide the initial attention preferences.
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
    correction = _gelu(combined @ w["gate"] + w["bias"]) @ w["readout"]
    return w["base"] + direct + correction


def _drop(rng: np.random.Generator, batch: np.ndarray, rate: float) -> mx.array:
    """Apply the same mask to every photograph in one trip."""
    shape = (len(batch), 1, batch.shape[2])
    keep = rng.random(shape, dtype=np.float32) >= rate
    return mx.array(batch.astype(np.float32) * (keep / (1 - rate)).astype(np.float32))


def _train(
    images: np.ndarray,
    similarities: np.ndarray,
    hints: np.ndarray,
    targets: np.ndarray,
    seed: int,
    epochs: int = _EPOCHS,
    *,
    extra_loss: Callable[[mx.array, mx.array], mx.array] | None = None,
    criterion: Callable[[mx.array, mx.array], mx.array] | None = None,
) -> coverage.Weights:
    if criterion is not None and extra_loss is not None:
        raise ValueError("Use either a replacement loss or an extra term.")
    rng = np.random.default_rng(seed)
    w = _initialize(rng, images.shape[-1], hints.shape[-1])
    mx.eval(w)
    optimizer = optim.AdamW(0.0013, weight_decay=0.12)
    weights = mx.array([0.32, 0.42, 0.26])

    def loss(w, x, s, h, y):
        logits = scores(w, x, s, h)
        if criterion is not None:
            return criterion(logits, y)
        error = mx.logaddexp(logits, mx.zeros_like(logits)) - y * logits
        value = mx.mean(mx.sum(error * weights, axis=-1))
        if extra_loss is not None:
            value = value + extra_loss(logits, y)
        return value

    step = mx.value_and_grad(loss)
    for _ in range(epochs):
        order = rng.permutation(np.arange(len(images)))
        for start in range(0, len(order), _BATCH):
            rows = order[start : start + _BATCH]
            value, gradients = step(
                w,
                _drop(rng, images[rows], 0.42),
                mx.array(similarities[rows].astype(np.float32)),
                _drop(rng, hints[rows], 0.20),
                mx.array(targets[rows]),
            )
            w = optimizer.apply_gradients(gradients, w)
            mx.eval(value, w, optimizer.state)
    return {k: np.asarray(v) for k, v in w.items()}


def fit(
    images: np.ndarray,
    similarities: np.ndarray,
    fields: np.ndarray,
    targets: np.ndarray,
    holdout: int | None,
) -> coverage.Weights:
    """Use only the training albums for both scaling and optimization."""
    sample = fields.reshape(-1, fields.shape[-1])
    mean, sd = sample.mean(axis=0), np.maximum(sample.std(axis=0), 1e-6)
    within = np.stack([coverage.standard(row) for row in fields])
    hints = np.concatenate(
        [np.clip((fields - mean) / sd, -4, 4), np.clip(within, -4, 4)], axis=2
    ).astype(np.float32)
    shift = 0 if holdout is None else 171 * holdout
    with mx.stream(mx.cpu):
        members = [
            _train(images, similarities, hints, targets, seed + shift)
            for seed in _SEEDS
        ]
    network = {k: np.stack([m[k] for m in members]) for k in members[0]}
    return {"mean": mean, "sd": sd, **network}
