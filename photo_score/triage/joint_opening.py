"""Choose five photos together from the start of the Scene coverage edit."""

from itertools import combinations, islice

import numpy as np

from . import coverage

_BATCH = 4096


def pool_size(n: int) -> int:
    """Skip albums where there is no alternative to the first five."""
    limit = min(30, 3 * n // 10)
    return limit if limit >= 6 else 0


def _best_five(
    lead: np.ndarray, cost: np.ndarray, cancelled: coverage.Cancel
) -> np.ndarray | None:
    """Score each set once, summing its five merits and ten pair costs separately."""
    groups = combinations(range(len(lead)), 5)
    winner = None
    best = -np.inf
    while True:
        if cancelled and cancelled():
            return None
        batch = np.fromiter(islice(groups, _BATCH), dtype=(np.intp, 5))
        if not len(batch):
            break
        values = sum(lead[i] for i in batch.T)
        values -= sum(cost[i, j] for i, j in combinations(batch.T, 2))
        index = values.argmax()
        # Combinations arrive in digest order. Keep the first maximum across batches.
        if values[index] > best:
            best = values[index]
            winner = batch[index].copy()
    if winner is None:  # The original five are always allowed.
        raise ValueError("No valid opening five.")
    return winner


def order(
    original: list[int],
    lead: np.ndarray,
    follow: np.ndarray,
    pooled: np.ndarray,
    vision: np.ndarray,
    topics: np.ndarray,
    cancelled: coverage.Cancel = None,
) -> list[int]:
    """Promote the winning set while preserving the sequential order in each part.

    Frame indices are in digest order. Only the first 30% (at most 30 frames)
    participate, even for albums much larger than the 100-frame study trips.
    """
    if cancelled and cancelled():
        return []
    limit = pool_size(len(original))
    if not limit:
        return original.copy()
    pool = np.array(sorted(original[:limit]))
    lead, follow = lead[pool].astype(float), follow[pool].astype(float)
    pooled, vision, topics = pooled[pool], vision[pool], topics[pool]
    visual = vision @ vision.T
    joint = 0.5 * (visual + pooled @ pooled.T)
    subject = coverage._round(topics @ topics.T)
    if not all(np.isfinite(x).all() for x in (lead, follow, joint, subject)):
        raise ValueError("Invalid opening estimates or similarities.")

    previous = np.isin(pool, original[:5])
    blocked = (np.maximum(visual, joint) > 0.8) & ~np.outer(previous, previous)
    overlap = 0.8 * np.maximum((joint - 0.70) / 0.30, 0) ** 1.5
    overlap += 0.2 * np.clip((subject - 0.60) / 0.40, 0, 1) ** 1.5
    near = np.clip((visual - 0.86) / 0.10, 0, 1)
    repeat = np.clip(np.maximum(joint - 0.85, visual - 0.86) / 0.075, 0, 1)
    cost = 0.25 * overlap ** (2 / 3) + 6 * near + 6 * repeat
    cost = (cost + cost.T) * 0.5
    cost[blocked] = np.inf
    winner = _best_five(lead, cost, cancelled)
    if winner is None:
        return []

    # Rank independently of the winning set. New close pairs incur a soft
    # penalty here so that every candidate can still receive a position.
    sequential = []
    used = np.zeros(limit, dtype=bool)
    repeated = np.zeros(limit, dtype=bool)
    covered, closest, strongest = np.zeros((3, limit))
    for position in range(1, min(10, limit) + 1):
        if cancelled and cancelled():
            return []
        opening = position <= 5
        merit, weight = (lead, 0.25) if opening else (follow, 0.40)
        score = merit - weight * covered ** (2 / 3)
        score -= 6 * min(1.0, (5 / position) ** 2) * closest
        if opening:
            score -= 6 * strongest
            score[repeated] -= 6
        score[used] = -np.inf
        pick = int(np.argmax(score))
        sequential.append(int(pool[pick]))
        used[pick] = True
        covered += overlap[pick]
        closest = np.maximum(closest, near[pick])
        strongest = np.maximum(strongest, repeat[pick])
        repeated |= blocked[pick]

    # A joint winner can be outside the sequential ten.
    prefix = sequential + [i for i in original[:limit] if i not in sequential]
    selected = set(pool[winner])
    return sorted(prefix, key=lambda i: i not in selected) + original[limit:]
