"""A training loss on the number of exact choices in a fixed-size set. See NINE.md."""

from typing import NamedTuple

import numpy as np


class Result(NamedTuple):
    loss: np.ndarray
    gradient: np.ndarray
    probabilities: np.ndarray


def _forward(weights: np.ndarray, slots: int) -> np.ndarray:
    """Probability of each count in each prefix, truncated only above slots."""
    batch, n, _ = weights.shape
    table = np.zeros((n + 1, batch, min(slots, n) + 1))
    table[0, :, 0] = 1
    for i, (skip, take) in enumerate(weights.transpose(1, 2, 0)):
        table[i + 1] = table[i] * skip[:, None]
        table[i + 1, :, 1:] += table[i, :, :-1] * take[:, None]
    return table


def _reverse(weights: np.ndarray, table: np.ndarray, adjoint: np.ndarray) -> np.ndarray:
    """Reverse the count recurrence to differentiate with respect to the logits."""
    gradient = np.empty(weights.shape[:2])
    for i in range(len(table) - 2, -1, -1):
        skip, take = weights[:, i].T
        a = np.einsum("ij,ij->i", adjoint[:, 1:], table[i, :, :-1])
        b = np.einsum("ij,ij->i", adjoint, table[i])
        gradient[:, i] = (a - b) * take * skip
        current = adjoint * skip[:, None]
        current[:, :-1] += adjoint[:, 1:] * take[:, None]
        adjoint = current
    return gradient


def evaluate(
    scores: np.ndarray,
    selected: np.ndarray,
    *,
    slots: int = 30,
    required: int = 9,
    temperature: float = 0.6,
    kind: str = "log",
) -> Result:
    """Return one loss and gradient per ballot. No averaging across ballots here.

    Each row in selected is a list of zero-based frame numbers. Our training
    sets have enough choices and alternatives for counts from zero through
    the length of the ballot. The output probabilities use this order.
    """
    scores = np.asarray(scores, dtype=np.float64)
    selected = np.asarray(selected)
    if scores.ndim != 2 or selected.ndim != 2 or len(scores) != len(selected):
        raise ValueError("Expected one score vector and index vector per ballot.")
    batch, size = scores.shape
    k = selected.shape[1]
    if (
        not batch
        or not np.isfinite(scores).all()
        or not np.isfinite(temperature)
        or temperature <= 0
        or type(slots) is not int
        or type(required) is not int
        or not 1 <= required <= k <= slots <= size - k
    ):
        raise ValueError("Invalid scores, temperature, ballot size or budget.")
    if (
        not np.issubdtype(selected.dtype, np.integer)
        or selected.min() < 0
        or selected.max() >= size
        or (np.diff(np.sort(selected, axis=1), axis=1) == 0).any()
    ):
        raise ValueError("Each ballot needs distinct valid indices.")

    # A shift and per-item scaling cancel when conditioned on the set size.
    # Place the pivot at the last available slot, keeping likely counts in range.
    pivot = np.partition(scores, size - slots, axis=1)[:, size - slots]
    offset = (scores - pivot[:, None]) / temperature
    small = np.exp(-np.abs(offset))
    skip = np.where(offset > 0, small, 1)
    take = np.where(offset > 0, 1, small)
    weights = np.stack((skip, take), axis=-1) / (1 + small[:, :, None])

    rows = np.arange(batch)[:, None]
    other = np.ones_like(scores, dtype=bool)
    other[rows, selected] = False
    remaining = np.nonzero(other)[1].reshape(batch, size - k)
    winners, rest = weights[rows, selected], weights[rows, remaining]
    before = _forward(winners, slots)
    outside = _forward(rest, slots)
    counts = np.arange(k + 1)
    a = before[-1]
    b = outside[-1][:, slots - counts]
    mass = a * b
    denom = mass.sum(axis=1, keepdims=True)
    if (denom <= 0).any():
        raise FloatingPointError("The fixed-size event has underflowed.")
    probs = mass / denom
    goal = counts >= required
    if kind == "log":
        success = mass[:, goal].sum(axis=1, keepdims=True)
        if (success <= 0).any():
            raise FloatingPointError("The required overlap has underflowed.")
        loss = (np.log(denom) - np.log(success)) / size
        derivative = (1 / denom - goal / success) / size
    elif kind in ("hits", "chance"):
        gain = counts / size if kind == "hits" else goal / k
        mean = (probs * gain).sum(axis=1, keepdims=True)
        loss = -mean
        derivative = (mean - gain) / denom
    else:
        raise ValueError("Expected log, hits or chance.")

    right = np.zeros_like(outside[-1])
    right[:, slots - counts] = derivative * a
    gradient = np.empty_like(scores)
    gradient[rows, selected] = _reverse(winners, before, derivative * b)
    gradient[rows, remaining] = _reverse(rest, outside, right)
    if not np.isfinite(gradient).all():
        raise FloatingPointError(
            "The training gradient is outside the numerical range."
        )
    return Result(loss[:, 0], gradient / temperature, probs)
