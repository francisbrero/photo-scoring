"""Combine album rankings without using the magnitude of the original margins."""

import numpy as np


def _bounds(row: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Zero-based range of each value's occupied positions, best first."""
    ordered = np.sort(-row)
    return np.searchsorted(ordered, -row), np.searchsorted(ordered, -row, side="right")


def _scaled(row: np.ndarray) -> np.ndarray:
    centered = row - row.mean(axis=-1, keepdims=True)
    sd = row.std(axis=-1, keepdims=True)
    return np.divide(centered, sd, out=np.zeros_like(centered), where=sd > 1.0e-12)


def _spacing(merit: np.ndarray, original: np.ndarray) -> np.ndarray:
    rows = []
    for scores, source in zip(merit, original, strict=True):
        left, right = _bounds(scores)
        prefix = np.r_[0.0, np.cumsum(np.sort(source)[::-1])]
        rows.append((prefix[right] - prefix[left]) / (right - left))
    return np.stack(rows)


def positions(values: np.ndarray) -> np.ndarray:
    """Rank one is best. A tie occupies its mean rank."""
    x = np.asarray(values, dtype=np.float64)
    if (
        x.ndim != 3
        or x.shape[0] < 1
        or x.shape[1] != 2
        or x.shape[2] < 2
        or not np.isfinite(x).all()
    ):
        raise ValueError("Expected two finite scores per photo in each family.")
    ranks = np.empty_like(x)
    for i, family in enumerate(x):
        for j, scores in enumerate(family):
            left, right = _bounds(scores)
            ranks[i, j] = (left + right + 1) * 0.5
    return ranks


def combine(values: np.ndarray, original: np.ndarray) -> dict[str, np.ndarray]:
    """Return one row for the five-photo opening and one for the budget of thirty."""
    ranks = np.sort(positions(values), axis=0)
    base = np.asarray(original, dtype=np.float64)
    if base.shape != ranks.shape[1:] or not np.isfinite(base).all():
        raise ValueError("Original scores must match the two rankings.")
    modes = {
        "mean": -ranks.mean(0),
        "median": -np.median(ranks, axis=0),
        "rrf": (1 / (60 + ranks)).mean(0),
        "slots": (1 / (np.array([[5.0], [30.0]]) + ranks)).mean(0),
    }
    out = {}
    for name, row in modes.items():
        out[name + "-standard"] = _scaled(row)
        out[name + "-spacing"] = _scaled(_spacing(row, base))
    return out
