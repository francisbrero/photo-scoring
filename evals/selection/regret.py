"""Evaluate the same five-photo edit under several sets of per-photo scores."""

import itertools
from functools import lru_cache

import numpy as np


@lru_cache(maxsize=3)
def _candidates(size: int) -> tuple[np.ndarray, np.ndarray]:
    """Photo positions and flattened indices of the ten distinct pairs per edit."""
    groups = np.array(
        list(itertools.combinations(range(size), 5)), dtype=np.intp
    ).T.copy()
    pairs = np.stack([size * x + y for x, y in itertools.combinations(groups, 2)])
    return groups, pairs


def choose_five(
    scores: np.ndarray, pair_cost: np.ndarray
) -> dict[str, tuple[int, ...]]:
    """Compare mean utility, uncertainty and regret over all eligible sets of five.

    Each row is a model. Columns are already in file digest order for tie breaking.
    A positive infinite cost makes a pair ineligible under every model.
    """
    scores = np.asarray(scores, dtype=float)
    pair_cost = np.asarray(pair_cost, dtype=float)
    if scores.ndim != 2 or not (5 <= scores.shape[1] <= 30) or scores.shape[0] < 3:
        raise ValueError(
            "Use at least three models and between five and thirty photos."
        )
    size = scores.shape[1]
    if not np.isfinite(scores).all():
        raise ValueError("Use finite photo scores.")
    if (
        pair_cost.shape != (size, size)
        or not np.array_equal(pair_cost, pair_cost.T)
        or not np.all(pair_cost >= 0)
    ):
        raise ValueError("Use symmetric nonnegative pair costs.")

    groups, pairs = _candidates(size)
    cost = np.zeros(groups.shape[1])
    for edge in pairs:
        cost += pair_cost.ravel()[edge]
    if not np.isfinite(cost).any():
        raise ValueError("No eligible set of five.")

    utility = np.empty((len(scores), len(cost)))
    for row, values in zip(utility, scores, strict=True):
        row[:] = values[groups[0]]
        for column in groups[1:]:
            row += values[column]
    mean = utility.mean(0) - cost
    spread = utility.std(0)
    utility -= cost
    regret = utility.max(1, keepdims=True) - utility
    worst = regret.max(0)
    regret.partition(len(scores) - 3, axis=0)
    tail = regret[-3:].mean(0)

    def winner(index: int) -> tuple[int, ...]:
        return tuple(groups[:, index].tolist())

    return {
        "mean": winner(mean.argmax()),
        "stable": winner((mean - spread).argmax()),
        "worst": winner(worst.argmin()),
        "tail": winner(tail.argmin()),
    }
