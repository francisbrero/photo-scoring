"""Time gaps in a trip, from anonymous elapsed seconds and saved estimates.

A metadata sensitivity check only. See CAPTURE-GAPS.md.
"""

import numpy as np

SCALES = (5, 120, 3600)
CLOCK_COLUMNS = 4 * len(SCALES)


def columns(
    seconds: np.ndarray, similarity: np.ndarray, probability: np.ndarray
) -> np.ndarray:
    """Return one row per photo for each of the independent prediction folds.

    No timestamp is used as a tie breaker. The other photos with the same
    timestamp count for half a vote in each direction.
    """
    t = np.asarray(seconds, dtype=float)
    sim = np.asarray(similarity, dtype=float)
    p = np.asarray(probability, dtype=float)
    if (
        t.ndim != 1
        or len(t) < 2
        or sim.shape != (len(t), len(t))
        or p.ndim != 2
        or p.shape[0] != len(t)
        or p.shape[1] < 1
        or not np.isfinite(t).all()
        or not np.all(np.abs(sim) <= 1.001)
        or not np.all((0 <= p) & (p <= 1))
    ):
        raise ValueError(
            "Expected finite clocks, visual cosines and aligned probabilities."
        )
    gap = t[:, None] - t[None, :]
    before = 0.5 * (1 + np.sign(gap))
    visual = np.exp((np.minimum(1.0, sim) - 1.0) / 0.075)
    clock = []
    context = []
    for scale in SCALES:
        w = np.exp(-np.abs(gap) / scale)
        np.fill_diagonal(w, 0)
        clock.extend(
            [
                (w * before).sum(1),
                (w * (1.0 - before)).sum(1),
                np.log1p(w.sum(1)),
                w.max(1),
            ]
        )
        for weights in (w, w * visual):
            mass = weights.sum(1, keepdims=True)
            rivals = weights @ p
            strongest = (weights[..., None] * p[None, :, :]).max(1)
            context.extend(
                [
                    np.log1p(mass),
                    (weights * sim).sum(1, keepdims=True) / (1.0 + mass),
                    rivals,
                    strongest,
                    (mass * p - rivals) / (1.0 + mass),
                    weights.max(1, keepdims=True) * p - strongest,
                ]
            )
    clock = [x[:, None] for x in clock]
    fields = np.stack([np.broadcast_to(x, p.shape) for x in clock + context], axis=2)
    centered = fields - fields.mean(axis=0)
    return np.clip(centered / np.maximum(fields.std(axis=0), 1e-5), -5.0, 5.0)
