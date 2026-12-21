"""What reaches the answer, and how much that depends on the other photos."""

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from .rivals import align

NAMES = (
    "question-attention",
    "question-value",
    "last-attention",
    "last-value",
    "all",
    "common",
    "contrast",
    "opponents",
    "direction",
    "joint",
)


@dataclass(frozen=True)
class Evidence:
    """All arrays use (photo, query span, measure, question, head)."""

    mean: np.ndarray
    opponents: np.ndarray
    direction: np.ndarray


def summarize(layout: np.ndarray, scores: np.ndarray) -> Evidence:
    """Use two groups of opponents, each presented once forward then in reverse.

    Scores start with the layout axes (view, group, letter), followed by
    query span, measurement, question and head, with layers folded into heads.
    """
    order = np.asarray(layout)
    if (
        order.ndim != 3
        or len(order) != 4
        or not np.array_equal(order[1::2], order[::2, :, ::-1])
        or np.ndim(scores) != 7
        or np.shape(scores)[3:6] != (2, 2, 2)
    ):
        raise ValueError(
            "Expected two groups of opponents with forward and reversed views, two spans, two measures and two questions."
        )
    values = align(order, scores)
    forward, reverse = values[::2], values[1::2]
    first, second = (forward + reverse) / 2
    return Evidence(
        values.mean(axis=0),
        np.abs(first - second),
        np.abs(forward - reverse).mean(axis=0),
    )


def normalized(x: np.ndarray) -> np.ndarray:
    """Give each nonconstant group unit RMS row length within one album."""
    a = np.asarray(x, dtype=np.float64)
    if a.ndim < 2 or not a.size or not np.isfinite(a).all():
        raise ValueError("Expected a finite nonempty vector for each photograph.")
    z = a.reshape(len(a), -1)
    z = z - z.mean(axis=0)
    z /= np.maximum(np.sqrt(np.mean(z**2, axis=0)), 1e-5)
    np.clip(z, -5, 5, out=z)
    z -= z.mean(axis=0)
    rms = np.sqrt(np.sum(z * z) / len(z))
    return z / max(rms, 1e-12)


def representations(evidence: Evidence) -> Iterator[tuple[str, np.ndarray]]:
    """Ten frozen choices in EVIDENCE.md, in their original photo order."""
    x = evidence.mean
    for i, name in enumerate(NAMES[:4]):
        yield name, normalized(x[:, i // 2, i % 2])
    mean = normalized(x)
    yield "all", mean
    yield "common", normalized(x.mean(axis=3))
    yield "contrast", normalized(x[:, :, :, 0] - x[:, :, :, 1])
    opponents = normalized(evidence.opponents)
    yield "opponents", opponents
    direction = normalized(evidence.direction)
    yield "direction", direction
    yield "joint", np.column_stack([mean, opponents, direction]) / np.sqrt(3)
