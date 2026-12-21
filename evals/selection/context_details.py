"""Measure where an image comparison puts extra weight within each frame."""

import numpy as np
from .rivals import combine

LAYERS = (7, 12, 20, 28)
SUMMARIES = ("picture", "end", "focus", "difference")


def focus(weights: np.ndarray, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return focus and keep minus cut for each picture, with heads concatenated.

    Weights use axes (..., question, head, picture, token).
    Values use axes (..., head, picture, token, channel).
    """
    w = np.asarray(weights, dtype=np.float64)
    v = np.asarray(values, dtype=np.float64)
    if (
        w.ndim < 4
        or v.ndim != w.ndim
        or w.shape[-4] != 2
        or not w.size
        or not v.size
        or w.shape[:-4] != v.shape[:-4]
        or w.shape[-3:] != v.shape[-4:-1]
        or not np.isfinite(w).all()
        or not np.isfinite(v).all()
        or (w < 0).any()
    ):
        raise ValueError(
            "Expected two nonnegative attention maps on the same tokens as the values."
        )
    total = w.sum(axis=-1, keepdims=True)
    if np.any(total <= 0) or not np.isfinite(total).all():
        raise ValueError("Each picture needs positive attention in each head.")
    extra = w / total - 1 / w.shape[-1]
    result = np.einsum("...qhpt,...hptc->...qphc", extra, v)
    flat = result.reshape(*result.shape[:-2], -1)
    keep, cut = flat[..., 0, :, :], flat[..., 1, :, :]
    return (keep + cut) / 2, keep - cut


def album(layout: np.ndarray, vectors: np.ndarray) -> np.ndarray:
    """Map all four views to one unit vector per picture, layer and summary.

    Vectors use axes (view, group, letter, layer, summary, channel).
    """
    if (
        np.ndim(vectors) != 6
        or np.shape(vectors)[0] != 4
        or np.shape(vectors)[3:5] != (len(LAYERS), len(SUMMARIES))
    ):
        raise ValueError("Expected four views of every layer and summary.")
    x = combine(layout, vectors)
    length = np.linalg.norm(x, axis=-1, keepdims=True)
    return np.divide(x, length, out=np.zeros_like(x), where=length > 0).astype(
        np.float32
    )
