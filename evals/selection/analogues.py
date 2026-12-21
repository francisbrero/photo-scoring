"""Cross-trip matches on frozen numeric records. See ANALOGUES.md."""

from collections.abc import Iterator

import numpy as np

from .cross_direction import WIDTHS

MEASURES = ("appearance", "role", "combined")


def restore(
    packed: np.ndarray, cosines: np.ndarray, widths: tuple[int, ...] = WIDTHS
) -> np.ndarray:
    """Undo album normalization using the first two moments of each saved view."""
    x = np.array(packed, dtype=np.float32, copy=True)
    if (
        x.ndim != 2
        or len(x) < 2
        or not widths
        or min(widths) < 1
        or x.shape[1] != sum(widths)
        or cosines.shape != (len(widths), len(x), len(x))
        or not np.isfinite(x).all()
        or not np.isfinite(cosines).all()
    ):
        raise ValueError(
            "Expected finite per-photo measurements and matching within-trip cosines."
        )
    for view, gram in zip(
        np.split(x, np.cumsum(widths)[:-1], axis=1), cosines, strict=True
    ):
        center = view.mean(axis=0, dtype=np.float64).astype(np.float32)
        common = gram.mean(dtype=np.float64)
        variation = np.diagonal(gram).mean(dtype=np.float64) - common
        if common < -0.001 or variation < -0.001:
            raise ValueError("Inconsistent cosine moments.")
        view -= center
        rms = np.linalg.norm(view) / np.sqrt(len(view))
        view *= np.sqrt(max(0.0, variation)) / max(rms, 1.0e-8)
        view += center * (
            np.sqrt(max(0.0, common)) / max(float(np.linalg.norm(center)), 1.0e-8)
        )
        lengths = np.linalg.norm(view, axis=1, keepdims=True)
        if np.any(lengths < 1.0e-8):
            raise ValueError("Missing direction in a saved view.")
        view /= lengths * np.sqrt(len(widths))
    return x


def blocks(left: np.ndarray, right: np.ndarray) -> Iterator[tuple[str, np.ndarray]]:
    """One matrix product gives both directions for every cross-trip pair."""
    if (
        left.ndim != 3
        or right.ndim != 3
        or left.shape[2] != right.shape[2]
        or min(*left.shape, *right.shape) < 1
        or not np.isfinite(left).all()
        or not np.isfinite(right).all()
    ):
        raise ValueError("Expected two batches of restored trips of the same width.")
    n = left.shape[2]
    look = (left.reshape(-1, n) @ right.reshape(-1, n).T).reshape(
        *left.shape[:2], *right.shape[:2]
    )
    yield MEASURES[0], look

    # Double centering the cross-products avoids a second large multiply.
    def lengths(x):
        return np.linalg.norm(x - x.mean(axis=1, keepdims=True), axis=2)

    a, b = lengths(left), lengths(right)
    role = look - look.mean(axis=1, keepdims=True)
    role -= role.mean(axis=3, keepdims=True)
    scale = a[:, :, None, None] * b[None, None, :, :]
    valid = scale > 1.0e-8
    np.divide(role, scale, out=role, where=valid)
    role[~valid] = 0.0
    yield MEASURES[1], role
    yield MEASURES[2], 0.5 * (look + role)


def closest(similarity: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Take a single match per other trip. Input order resolves exact ties."""
    if (
        similarity.ndim != 4
        or min(similarity.shape) < 1
        or not np.isfinite(similarity).all()
    ):
        raise ValueError("Expected a complete block of cross-trip similarities.")
    positions = similarity.argmax(axis=3)
    return positions, np.take_along_axis(similarity, positions[..., None], axis=3)[
        ..., 0
    ]


def neighbors(
    similarities: np.ndarray, positions: np.ndarray, sources: np.ndarray, count: int
) -> tuple[np.ndarray, np.ndarray]:
    """Filter out ineligible albums *before* selecting the closest ones."""
    if (
        similarities.ndim != 2
        or positions.shape != similarities.shape
        or sources.dtype != np.bool_
        or sources.shape != (similarities.shape[1],)
        or not np.issubdtype(positions.dtype, np.integer)
        or not 1 <= count <= sources.sum()
    ):
        raise ValueError("Expected a source mask with enough eligible trips.")
    eligible = np.flatnonzero(sources)
    scores = similarities[:, eligible]
    if not np.isfinite(scores).all():
        raise ValueError("Missing match on an eligible trip.")
    trips = eligible[np.argsort(-scores, axis=1, kind="stable")[:, :count]]
    rows = np.take_along_axis(positions, trips, axis=1)
    if (rows < 0).any() or (rows >= len(positions)).any():
        raise ValueError("Expected valid photo indices on the eligible trips.")
    return trips, rows


def offsets(target: np.ndarray, prior: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return local corrections and a stand-alone control, both in log odds."""
    if (
        target.ndim != 2
        or target.shape != prior.shape
        or min(target.shape) < 1
        or not np.all((0 <= target) & (target <= 1))
        or not np.all((0 <= prior) & (prior <= 1))
    ):
        raise ValueError("Expected matching fractional votes and probabilities.")
    y, p = target.astype(float), prior.astype(float)
    step = (y - p).sum(axis=1) / (2.0 + (p * (1.0 - p)).sum(axis=1))
    mean = (1.0 + y.sum(axis=1)) / (10.0 + y.shape[1])
    return step, np.log(mean) - np.log1p(-mean)
