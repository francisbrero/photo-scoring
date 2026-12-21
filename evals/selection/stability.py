"""Evaluate the stability of an album network under balanced input dropout."""

import numpy as np


def masks(fit: int, width: int, *, image: bool) -> np.ndarray:
    """Two independent blocks of 50 draws, fixed across photos and trips."""
    if fit not in (0, 1, 2) or width < 1:
        raise ValueError("Expected one of three fits and a positive input width.")
    keep = 29 if image else 40
    base = 268000 + 100 * fit + int(not image)
    order = np.broadcast_to(np.arange(50, dtype=np.uint8)[:, None], (50, width))
    draws = np.concatenate(
        [np.random.default_rng(base + 10 * i).permuted(order, axis=0) for i in range(2)]
    )
    return (draws < keep).astype(np.float32) * np.float32(50 / keep)


def _standard(x: np.ndarray, axis: int = -1) -> np.ndarray:
    diff = x - x.mean(axis=axis, keepdims=True)
    scale = x.std(axis=axis, keepdims=True)
    return np.divide(diff, scale, out=np.zeros_like(diff), where=scale > 1.0e-8)


def forecasts(logits: np.ndarray) -> np.ndarray:
    """For each draw, combine all three fits and return the two scores per photo."""
    x = np.asarray(logits, dtype=np.float64)
    if (
        x.ndim != 4
        or x.shape[0] != 3
        or x.shape[1] == 0
        or x.shape[2] < 2
        or x.shape[3] != 3
        or not np.isfinite(x).all()
    ):
        raise ValueError("Expected three fits with three logits per draw and photo.")
    y = _standard(x, axis=2).mean(axis=0)
    return _standard(np.stack([y[:, :, 0], y.mean(axis=2)], axis=1))


def readouts(values: np.ndarray) -> dict[str, np.ndarray]:
    """Summarize draw-by-score-by-photo estimates. Larger ranks are better."""
    x = np.asarray(values, dtype=np.float64)
    if (
        x.ndim != 3
        or x.shape[0] < 2
        or x.shape[1] != 2
        or x.shape[2] < 2
        or not np.isfinite(x).all()
    ):
        raise ValueError("Expected multiple draws of opening and coverage estimates.")
    mean = x.mean(axis=0)
    sd = x.std(axis=0)
    # The fraction strictly below plus half the fraction tied gives a midrank.
    column = x[:, :, :, None]
    row = x[:, :, None, :]
    percentile = (column > row).mean(axis=(0, 3)) + 0.5 * (column == row).mean(
        axis=(0, 3)
    )
    return {
        "mean": _standard(mean),
        "lower": _standard(mean - sd),
        "upper": _standard(mean + sd),
        "rank": _standard(percentile),
    }
