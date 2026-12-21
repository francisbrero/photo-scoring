"""Representative coverage and exact selection of five for FACILITY.md."""

from functools import lru_cache
from itertools import combinations

import numpy as np


def measures(cosines: np.ndarray, merit: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pair similarities and uniform, density-adjusted and merit-adjusted weights."""
    c = np.asarray(cosines, dtype=np.float64)
    x = np.asarray(merit, dtype=np.float64)
    if (
        x.ndim != 1
        or not x.size
        or c.shape != (len(x), len(x))
        or not np.isfinite(x).all()
        or not np.isfinite(c).all()
        or not np.allclose(c, c.T)
    ):
        raise ValueError("Expected finite scores and a symmetric cosine matrix.")
    sim = np.exp((c.clip(-1, 1) - 1) / 0.13)
    np.fill_diagonal(sim, 1)
    density = 1 / sim.sum(axis=1)
    weights = np.column_stack(
        [np.ones(len(x)), density, density * np.exp(x.clip(-2, 2))]
    )
    return sim, weights / weights.mean(axis=0)


def increments(sim: np.ndarray, covered: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """The gain for adding each possible photo to an existing set."""
    return np.maximum(sim - covered, 0) @ weights


@lru_cache(maxsize=3)
def _groups(n: int) -> np.ndarray:
    if not 5 <= n <= 30:
        raise ValueError("The opening study considers five to thirty candidates.")
    return np.array(list(combinations(range(n), 5)), dtype=np.int32)


def opening(
    merit: np.ndarray,
    cost: np.ndarray,
    cosines: np.ndarray,
) -> np.ndarray:
    """Maximize all six objectives, returning the unchanged control first.

    Output rows after the control are in weight order, each at 0.05 then 0.20.
    The input order determines ties. Infinite pair costs forbid co-selection.
    """
    sim, weights = measures(cosines, merit)
    if (
        cost.shape != sim.shape
        or np.isnan(cost).any()
        or (cost < 0).any()
        or not np.allclose(cost, cost.T)
    ):
        raise ValueError("Expected symmetric nonnegative pair costs.")
    groups = _groups(len(merit))
    base = np.zeros(len(groups))
    for ix in groups.T:
        base += merit[ix]
    for i, j in combinations(groups.T, 2):
        base -= cost[i, j]
    if not np.isfinite(base).any():
        raise ValueError("No allowed five-photo edit.")

    # The first three and final two positions share many subproblems.
    left = np.array(list(combinations(range(len(merit) - 2), 3)))
    index = np.empty((len(merit),) * 3, dtype=int)
    index[tuple(left.T)] = np.arange(len(left))
    initial = sim[left].max(axis=1)
    pairs = np.maximum(sim[:, None, :], sim[None, :, :])
    bonus = np.empty((len(groups), 3))
    for start in range(0, len(groups), 8192):
        batch = slice(start, start + 8192)
        a, b, c, d, e = groups[batch].T
        first = initial[index[a, b, c]]
        bonus[batch] = np.maximum(first, pairs[d, e]) @ weights
    winners = [base.argmax()]
    for change in bonus.T:
        for scale in (0.05, 0.20):
            winners.append(np.argmax(base + scale * change))
    return groups[winners]
