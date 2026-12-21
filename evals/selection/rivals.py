"""Numerical reference for the multi-image comparison in RIVALS.md."""

import numpy as np


def evidence(weights: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Summarize one head's image tokens for several queries.

    Weights have axes (..., query, photo, token), values (..., photo, token, channel).
    Drop text tokens from both before calling. Retain the same leading axes.
    """
    w = np.asarray(weights, dtype=np.float64)
    v = np.asarray(values, dtype=np.float64)
    if (
        w.ndim < 3
        or w.ndim != v.ndim
        or not w.size
        or not v.size
        or w.shape[:-3] != v.shape[:-3]
        or w.shape[-2:] != v.shape[-3:-1]
        or not np.isfinite(w).all()
        or not np.isfinite(v).all()
        or (w < 0).any()
    ):
        raise ValueError(
            "Expected finite values and nonnegative attention on the same tokens."
        )
    mass = w.sum(axis=(-2, -1), keepdims=True)
    if not np.isfinite(mass).all() or (mass <= 0).any():
        raise ValueError("Each query needs positive image attention.")
    w = w / mass
    share = w.sum(axis=-1)
    parts = np.einsum("...qit,...itc->...qic", w, v)
    total = parts.sum(axis=-2, keepdims=True)
    projection = (parts * total).sum(axis=-1) / np.maximum(
        (total * total).sum(axis=-1), 1e-8
    )
    return np.log(np.maximum(share, 1e-8)), projection


def combine(
    layout: np.ndarray, scores: np.ndarray, *, adjust: bool = True
) -> np.ndarray:
    """Map all presentations of one album back to its original image order."""
    order = np.asarray(layout)
    x = np.asarray(scores, dtype=np.float64)
    if (
        order.ndim != 3
        or order.dtype.kind not in "iu"
        or not order.size
        or x.shape[:3] != order.shape
        or not x.size
        or not np.isfinite(x).all()
    ):
        raise ValueError(
            "Expected one score vector per presentation, group and letter."
        )
    positions = order.reshape(len(order), -1)
    if not np.all(np.sort(positions, axis=1) == np.arange(positions.shape[1])):
        raise ValueError("Each presentation must include every photo once.")
    if adjust:
        x = x - x.mean(axis=1, keepdims=True)
    by_image = x.reshape(*positions.shape, *x.shape[3:])
    return by_image[np.arange(len(order))[:, None], positions.argsort(axis=1)].mean(
        axis=0
    )


def ridge(train: np.ndarray, targets: np.ndarray, query: np.ndarray) -> np.ndarray:
    """Estimate centered inclusion rates. Fit scaling and coefficients on training data alone."""
    x, y, z = (np.asarray(v, dtype=np.float64) for v in (train, targets, query))
    if (
        x.ndim != 2
        or z.ndim != 2
        or x.shape[1] != z.shape[1]
        or y.shape != (len(x),)
        or any(not v.size or not np.isfinite(v).all() for v in (x, y, z))
        or np.any((y < 0) | (y > 1))
    ):
        raise ValueError(
            "Expected aligned, finite feature matrices and training selection rates."
        )
    scale = np.maximum(np.sqrt(np.mean(x * x, axis=0)), 1e-5)
    x, z = ((a / scale).clip(-5, 5) for a in (x, z))
    size = x.shape[1]
    if len(x) <= size:
        # The dual and primal forms use the same normalized linear kernel.
        return (z @ x.T / size) @ np.linalg.solve(
            x @ x.T / size + np.eye(len(x)), y - 0.1
        )
    return z @ np.linalg.solve(x.T @ x + size * np.eye(size), x.T @ (y - 0.1))
