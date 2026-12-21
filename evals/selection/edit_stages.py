"""Likelihood of a partially observed edit, using the existing three outputs.

The album network uses the order five, ten, thirty. See EDIT-STAGES.md.
"""

from collections.abc import Sequence
from types import ModuleType

import numpy as np

from .edit_tiers import _check

ORDERS = ("shortlist", "favorites")
# Offsets from the marginal intercepts in fit_coverage_network._initialize.
_BASE = np.array([-2.94, -2.2, -0.8473])
_INITIAL = {
    "shortlist": np.log([5 / 5, 10 / 20, 30 / 70]),
    "favorites": np.log([5 / 95, 5 / 90, 20 / 70]),
}


def observations(edits: Sequence[list[int]]) -> np.ndarray:
    """Count first five, second five, next twenty, outside 30, and outside 10 only."""
    if not edits:
        raise ValueError("Expected at least one edit.")
    counts = np.zeros((100, 5), dtype=np.float32)
    for edit in edits:
        if len(edit) not in (10, 30):
            raise ValueError("Expected an edit of ten or thirty photos.")
        _check(edit, len(edit))
        category = np.full(100, 3 if len(edit) == 30 else 4)
        ix = np.array(edit) - 1
        category[ix[:5]] = 0
        category[ix[5:10]] = 1
        category[ix[10:]] = 2
        counts[np.arange(100), category] += 1
    return counts / len(edits)


def log_masses(logits, order: str, *, xp: ModuleType = np):
    """Stable log masses of the four disjoint outcomes, in rank order."""
    if order not in ORDERS or logits.shape[-1] != 3:
        raise ValueError("Expected three outputs and a known decision order.")
    shift = _INITIAL[order] - _BASE
    z = logits + xp.array(shift.tolist(), dtype=logits.dtype)
    hit = -xp.logaddexp(-z, 0.0)
    miss = -xp.logaddexp(z, 0.0)
    if order == "shortlist":
        ten = hit[..., 2] + hit[..., 1]
        return (
            ten + hit[..., 0],
            ten + miss[..., 0],
            hit[..., 2] + miss[..., 1],
            miss[..., 2],
        )
    outside_ten = miss[..., 0] + miss[..., 1]
    return (
        hit[..., 0],
        miss[..., 0] + hit[..., 1],
        outside_ten + hit[..., 2],
        outside_ten + miss[..., 2],
    )


def loss(logits, observed, order: str, *, xp: ModuleType = np):
    """Mean negative log likelihood. A short edit collapses the last two bins."""
    if observed.shape != (*logits.shape[:-1], 5):
        raise ValueError("Expected five observation counts per photo.")
    bins = log_masses(logits, order, xp=xp)
    outside_ten = xp.logaddexp(bins[2], bins[3])
    return -xp.mean(xp.sum(observed * xp.stack([*bins, outside_ten], axis=-1), axis=-1))


def cumulative(logits: np.ndarray, order: str) -> np.ndarray:
    """Marginal log odds for the three sizes, for unchanged downstream ranking."""
    if not np.isfinite(logits).all():
        raise ValueError("Expected finite predictions.")
    five, next_five, twenty, outside = log_masses(
        np.asarray(logits, dtype=float), order
    )
    ten = np.logaddexp(five, next_five)
    past_ten = np.logaddexp(twenty, outside)
    return np.stack(
        [
            five - np.logaddexp(next_five, past_ten),
            ten - past_ten,
            np.logaddexp(ten, twenty) - outside,
        ],
        axis=-1,
    )
