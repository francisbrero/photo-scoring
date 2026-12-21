"""Combine frozen held-region predictions using the rules in SOURCES.md."""

import numpy as np


def standardize(values: np.ndarray) -> np.ndarray:
    """Center across photos (axis 1), separately in each trip and column."""
    return (values - values.mean(axis=1, keepdims=True)) / np.maximum(
        values.std(axis=1, keepdims=True), 1e-7
    )


def estimates(predictions: np.ndarray) -> np.ndarray:
    """Return one adjustment per picture for the opening and the full budget."""
    x = np.asarray(predictions, dtype=np.float64)
    if x.ndim != 3 or x.shape[-1] != 5 or not x.size or not np.isfinite(x).all():
        raise ValueError("Expected five finite predictions per photograph.")
    z = standardize(x)
    return standardize(
        np.stack(
            [z[:, :, idx].mean(axis=-1) for idx in ([0, 1, 3], [1, 2, 3])], axis=-1
        )
    )


def correlations(scores: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Estimate source correlations and compute the weights for one trip at a time."""
    x = np.asarray(scores, dtype=np.float64)
    if x.ndim != 3 or not x.size or not np.isfinite(x).all():
        raise ValueError("Expected finite scores for each trip, photograph and source.")
    corr = x.swapaxes(1, 2) @ x / x.shape[1]
    raw = np.linalg.solve(
        corr + 0.5 * np.eye(x.shape[2]), np.ones((*corr.shape[:2], 1))
    )[:, :, 0]
    clipped = np.maximum(raw, 0)
    return corr, clipped / clipped.sum(axis=1, keepdims=True)


def _percentiles(scores: np.ndarray) -> np.ndarray:
    """Return one-based midranks divided by the album size along axis one."""
    order = np.argsort(scores, axis=1)
    ordered = np.take_along_axis(scores, order, axis=1)
    breaks = ordered[:, 1:] != ordered[:, :-1]
    end = np.ones_like(ordered[:, :1], dtype=bool)
    idx = np.arange(1, scores.shape[1] + 1)[None, :, None]
    left = np.maximum.accumulate(
        np.where(np.concatenate([end, breaks], axis=1), idx, 0), axis=1
    )
    right = np.minimum.accumulate(
        np.where(np.concatenate([breaks, end], axis=1), idx, scores.shape[1])[:, ::-1],
        axis=1,
    )[:, ::-1]
    result = np.empty_like(scores)
    np.put_along_axis(result, order, (left + right) / (2 * scores.shape[1]), axis=1)
    return result


def combine(scores: np.ndarray) -> dict[str, np.ndarray]:
    """Combine the eight standardized sources for one budget. No ballots are used."""
    x = np.asarray(scores, dtype=np.float64)
    _, weights = correlations(x)
    if x.shape[-1] != 8:
        raise ValueError("Expected one adjustment from each of the eight sources.")
    ordered = np.sort(x, axis=2)
    mean = x.mean(axis=2)
    sd = x.std(axis=2)
    ranks = _percentiles(x)
    signals = {
        "mean": mean,
        "median": ordered[:, :, 3:5].mean(axis=2),
        "high": ordered[:, :, -2],
        "low": ordered[:, :, 1],
        "plus": mean + sd,
        "minus": mean - sd,
        "ranks": ranks.mean(axis=2),
        "weighted": np.einsum("tsk,tk->ts", x, weights),
    }
    return {key: standardize(value) for key, value in signals.items()}
