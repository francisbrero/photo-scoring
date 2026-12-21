"""Spatial features and within-album correspondences for REGIONS.md."""

import numpy as np


def _unit(a: np.ndarray) -> np.ndarray:
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-8)


def _area(length: int) -> np.ndarray:
    """Fraction of each of four equal output bins occupied by each input bin."""
    out = np.arange(4)[:, None] * length
    src = np.arange(length) * 4
    overlap = np.minimum(out + length, src + 4) - np.maximum(out, src)
    return np.maximum(overlap, 0).astype(np.float32) / length


def cells(tokens: np.ndarray) -> np.ndarray:
    """Convert (..., height, width, channels) to 16 row-major unit vectors."""
    features = np.asarray(tokens, dtype=np.float32)
    if features.ndim < 3 or not features.size or not np.isfinite(features).all():
        raise ValueError("Expected finite spatial token grids.")
    h, w, dim = features.shape[-3:]
    area = (_area(h)[:, None, :, None] * _area(w)[None, :, None, :]).reshape(16, h * w)
    return _unit(area @ features.reshape(*features.shape[:-3], h * w, dim))


def compress(features: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Symmetric quantization in blocks of 64 channels after area pooling."""
    x = np.asarray(features, dtype=np.float32)
    if (
        x.ndim < 2
        or x.shape[-2] != 16
        or x.shape[-1] % 64
        or not x.size
        or not np.isfinite(x).all()
        or np.max(np.abs(x)) > 1.00001
    ):
        raise ValueError("Expected normalized cells with a multiple of 64 channels.")
    blocks = x.reshape(*x.shape[:-1], -1, 64)
    peak = np.max(np.abs(blocks), axis=-1)
    scale = peak / 127
    codes = np.rint(blocks / np.where(scale > 0, scale, 1)[..., None])
    return codes.astype(np.int8).reshape(x.shape), scale.astype(np.float16)


def restore(codes: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Restore the cell vectors and remove quantization-induced length changes."""
    if (
        codes.ndim < 2
        or codes.shape[-2] != 16
        or not codes.size
        or codes.dtype != np.int8
        or scale.dtype != np.float16
        or codes.shape[-1] % 64
        or scale.shape != (*codes.shape[:-1], codes.shape[-1] // 64)
        or not np.isfinite(scale).all()
        or scale.min() < 0
        or codes.min() < -127
    ):
        raise ValueError("Invalid spatial codes or scales.")
    blocks = codes.reshape(*scale.shape, 64) * scale.astype(np.float32)[..., None]
    return _unit(blocks.reshape(codes.shape))


def match(
    x: np.ndarray, similarities: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Map each cell to a distribution over all cells of four other photos.

    Photos must be in digest order. Each row of the distributions covers the
    four neighbors in return order, with row-major cells within each neighbor.
    """
    x = np.asarray(x, dtype=np.float32)
    s = np.asarray(similarities, dtype=np.float32)
    if (
        x.ndim != 3
        or not x.size
        or x.shape[1] != 16
        or len(x) < 5
        or s.shape != (4, len(x), len(x))
        or not np.isfinite(x).all()
        or not np.isfinite(s).all()
    ):
        raise ValueError("Expected one trip with 16 cells and four similarities.")
    n, _, d = x.shape
    scores = s.mean(axis=0)
    np.fill_diagonal(scores, -np.inf)
    near = np.argsort(-scores, kind="stable")[:, :4]
    centered = _unit(x - x.mean(axis=(0, 1)))
    cos = np.empty((n, 16, 64), np.float32)
    for i in range(0, n, 8):
        rows = slice(i, i + 8)
        rivals = centered[near[rows]].reshape(-1, 64, d)
        cos[rows] = centered[rows] @ rivals.transpose(0, 2, 1)
    maxima = cos.max(axis=-1)
    weight = np.exp((cos - maxima[..., None]) / 0.08)
    weight /= weight.sum(axis=-1, keepdims=True)
    return near, weight.astype(np.float16), maxima.astype(np.float16)
