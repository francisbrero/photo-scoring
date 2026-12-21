"""Compare entrants and incumbents with the same remaining shortlist.

Development only. All arguments are stored numbers. Indices are zero based,
and an order lists photo indices from the first review to the last.
"""

from __future__ import annotations

import numpy as np


def contests(order: np.ndarray, start: int, stop: int) -> tuple[np.ndarray, ...]:
    """Return one row per possible swap and the common context for that row."""
    order = np.asarray(order)
    if (
        order.ndim != 1
        or not np.issubdtype(order.dtype, np.integer)
        or not np.array_equal(np.sort(order), np.arange(len(order)))
        or not 0 <= start < stop < len(order)
    ):
        raise ValueError("Expected a complete permutation and a nonempty cutoff.")
    positions = np.repeat(np.arange(start, stop), len(order) - stop)
    outside = np.tile(order[stop:], stop - start)
    # Delete one incumbent. In particular its similarity to the entrant
    # cannot count as competition from a photo that stays in the shortlist.
    others = np.arange(stop - 1)[None, :]
    return order[positions], outside, order[others + (others >= positions[:, None])]


def outcomes(
    edits: np.ndarray, inside: np.ndarray, outside: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Count decisive votes. Each column of edits is one complete ballot."""
    if edits.ndim != 2 or edits.dtype != bool:
        raise ValueError("Expected a boolean table by photo and editor.")
    a, b = edits[inside], edits[outside]
    return (b & ~a).sum(axis=1), (a & ~b).sum(axis=1)


def probability(log_odds: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.tanh(0.5 * log_odds))


def contrasts(
    fields: np.ndarray,
    similarity: np.ndarray,
    inside: np.ndarray,
    outside: np.ndarray,
    others: np.ndarray,
) -> np.ndarray:
    """Compare two photos, conditioning on possible substitutes among the rest.

    The first eight columns are the logits for five, ten and thirty, followed
    by the five visual estimates. Remaining columns are fixed album features.
    Each extra interaction uses the same multiplier in either direction.
    """
    base = fields[outside] - fields[inside]
    core = base[:, :8]
    p = probability(fields[:, 1])
    rivals = p[others]
    columns = [base, core * (p[inside] + p[outside])[:, None]]
    for matrix, threshold in zip(similarity, (0.86, 0.7, 0.6), strict=True):

        def pressure(index: np.ndarray) -> np.ndarray:
            score = matrix[index[:, None], others]
            support = np.clip((score - threshold) / (1 - threshold), 0, 1)
            evidence = support * rivals
            return np.column_stack(
                (
                    score.max(1),
                    support.sum(1),
                    evidence.max(1),
                    evidence.sum(1),
                )
            )

        difference = pressure(outside) - pressure(inside)
        closeness = matrix[inside, outside, None]
        columns.extend((difference, closeness * core, closeness * difference))
    return np.column_stack(columns)


def expected_gain(
    incumbent: np.ndarray, entrant: np.ndarray, correction: np.ndarray | float = 0.0
) -> np.ndarray:
    """Estimate change in hits from log odds and a conditional correction."""
    a, b = probability(incumbent), probability(entrant)
    decisive = a * (1 - b) + b * (1 - a)
    return decisive * np.tanh(0.5 * (entrant - incumbent + correction))


def exchange(order: np.ndarray, gain: np.ndarray, limit: int) -> np.ndarray:
    """Maximize total gain of at most limit disjoint positive exchanges.

    Rows are the last eligible shortlist positions, columns all positions
    beyond the cutoff. Dummy positions on both sides force exactly limit
    real pairings. Nonpositive edges can fill spare capacity at zero cost,
    and are discarded before applying any swaps.
    """
    from scipy.optimize import linear_sum_assignment

    gain = np.asarray(gain, dtype=float)
    if gain.ndim != 2 or not np.isfinite(gain).all():
        raise ValueError("Expected a finite matrix of gains.")
    n, m = gain.shape
    last = len(order) - m
    if (
        n > last
        or not 0 <= limit <= min(n, m)
        or order.ndim != 1
        or not np.array_equal(np.sort(order), np.arange(len(order)))
    ):
        raise ValueError("Incompatible gains, order or exchange limit.")
    result = order.copy()
    if not limit or not np.any(gain > 0):
        return result

    size = n + m - limit
    weights = np.zeros((size, size))
    weights[:n, :m] = np.maximum(0, gain)
    weights[n:, m:] = -np.inf
    i, j = linear_sum_assignment(weights, maximize=True)
    real = (i < n) & (j < m)
    i, j = i[real], j[real]
    positive = gain[i, j] > 0
    left, right = last - n + i[positive], last + j[positive]
    result[left], result[right] = order[right], order[left]
    return result
