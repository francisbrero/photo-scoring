"""Compare how each photo's nearest alternatives change across visual layers."""

from collections.abc import Callable, Mapping
from math import ceil

import numpy as np

from photo_score.inference.local.scene_stages import FG_SHAPE, PE_SHAPE, Assessment

_BATCH = 128
Source = Mapping[str, Assessment] | Callable[[str], Assessment]


def _summaries(
    stages: np.ndarray, cancelled: Callable[[], bool] | None
) -> np.ndarray | None:
    # Normalize each stored row, then compare directions from the album mean.
    x = stages.astype(np.float32, order="C", copy=True)
    x /= np.maximum(np.linalg.norm(x, axis=2, keepdims=True), 1e-7)
    x -= x.mean(axis=0)
    distance = np.linalg.norm(x, axis=2)
    x /= np.maximum(distance[:, :, None], 1e-7)
    vectors = x.transpose(1, 0, 2)

    n, count = distance.shape
    best, closeness, concentration, overlap = np.empty((4, n, count), np.float32)
    popularity = np.zeros_like(best)
    nearest = np.empty((n, count), np.intp)
    adjacent = np.empty((n, count - 1), np.float32)
    # Balance batches so a single leftover query cannot switch the BLAS
    # operation from matrix multiplication to a differently rounded dot product.
    size = ceil(n / ceil(n / _BATCH))
    for start in range(0, n, size):
        if cancelled and cancelled():
            return None
        stop = min(start + size, n)
        row = slice(start, stop)
        # Retain only one batch of queries against the full album. Every stage
        # excludes self with the same finite similarity used during the fit.
        sim = vectors[:, row] @ vectors.transpose(0, 2, 1)
        sim[:, np.arange(stop - start), np.arange(start, stop)] = -2
        weights = sim * 8
        weights -= weights.max(axis=2, keepdims=True)
        np.exp(weights, out=weights)
        weights /= weights.sum(axis=2, keepdims=True)

        best[row] = sim.max(axis=2).T
        nearest[row] = sim.argmax(axis=2).T
        closeness[row] = (weights * sim).sum(axis=2).T
        concentration[row] = (weights**2).sum(axis=2).T
        overlap[row] = (weights[:1] * weights).sum(axis=2).T
        adjacent[row] = (weights[1:] * weights[:-1]).sum(axis=2).T
        # Carry the running sum into the first query so float32 additions
        # follow the same order as an unbatched sum over all queries.
        weights[:, 0] += popularity.T
        popularity[:] = weights.sum(axis=1).T

    return np.column_stack(
        [
            distance,
            best,
            np.diff(best, axis=1),
            closeness,
            popularity,
            concentration,
            nearest[:, 1:] != nearest[:, :-1],
            overlap,
            adjacent,
        ]
    )


def fields(
    pe_stages: np.ndarray,
    fg_stages: np.ndarray,
    cancelled: Callable[[], bool] | None = None,
) -> np.ndarray | None:
    """Return 168 PE-Core and 87 FGAesQ fields standardized within one album."""
    if cancelled and cancelled():
        return None
    if (
        pe_stages.ndim != 3
        or pe_stages.shape[1:] != PE_SHAPE
        or fg_stages.shape != (len(pe_stages), *FG_SHAPE)
    ):
        raise ValueError("Invalid scene stage shapes.")
    if not len(pe_stages):
        return np.empty((0, 255), np.float32)

    parts = []
    for stages in (pe_stages, fg_stages):
        if stages.dtype.kind not in "fiu" or not np.isfinite(stages).all():
            raise ValueError("Invalid scene stage values.")
        values = _summaries(stages, cancelled)
        if values is None:
            return None
        parts.append(values)
    features = np.column_stack(parts)
    scaled = (features - features.mean(axis=0)) / np.maximum(features.std(axis=0), 1e-7)
    return np.clip(scaled, -4, 4)


def from_cache(
    keys: list[str],
    stages: Source,
    cancelled: Callable[[], bool] | None = None,
) -> np.ndarray | None:
    """Decode only the selected keys and retain the saved precision."""
    pe = np.empty((len(keys), *PE_SHAPE), dtype=np.float16)
    fg = np.empty((len(keys), *FG_SHAPE), dtype=np.float16)
    for i, key in enumerate(keys):
        if cancelled and cancelled():
            return None
        try:
            review = stages(key) if callable(stages) else stages[key]
            pe[i], fg[i] = review.vectors()
        except KeyError as exc:
            raise ValueError(
                "Missing scene measurements for the joint opening."
            ) from exc
    return fields(pe, fg, cancelled)
