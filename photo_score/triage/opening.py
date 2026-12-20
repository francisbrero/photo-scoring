"""Reorder just the first 15% of a two-encoder travel edit."""

from collections.abc import Callable, Mapping

import numpy as np

from photo_score.inference.local.apple import Scene

from .editor import _is_burst_pair


def refine(
    original: list[int],
    limit: int,
    estimates: np.ndarray,
    pooled: np.ndarray,
    vision: np.ndarray,
    cancelled: Callable[[], bool] | None,
) -> list[int]:
    """Apply the two standardized preferences in hash order for stable ties."""
    # A later pass may request only the opening. Its size and penalties
    # still refer to the full collection.
    n = len(vision)
    first = max(1, (5 * n) // 100)
    candidates = np.array(sorted(original[:limit]))
    visual = pooled[candidates]
    scenes = vision[candidates]
    strong, rest = estimates[candidates].T
    previous = np.isin(candidates, original[:first])
    chosen = []
    used = np.zeros(limit, dtype=bool)
    repeated = np.zeros(limit, dtype=bool)
    covered, nearest, shared = np.zeros((3, limit))

    for position in range(1, limit + 1):
        if cancelled and cancelled():
            return []
        opening = position <= first
        score = (strong if opening else rest).copy()
        score -= (0.25 if opening else 0.4) * covered ** (1 / 1.5)
        strength = 6 * min(1.0, (0.05 * n / position) ** 2)
        score -= strength * np.clip((nearest - 0.86) / 0.10, 0, 1)
        if opening:
            score -= 6 * np.clip(
                np.maximum(shared - 0.85, nearest - 0.86) / 0.075, 0, 1
            )
            score[repeated] -= 6
        score[used] = -np.inf
        pick = int(np.argmax(score))
        used[pick] = True
        chosen.append(int(candidates[pick]))

        # Keep one similarity row in memory at a time. Pairs already in the
        # first five percent are exempt from the extra penalty for new repeats.
        row = scenes @ scenes[pick]
        joint = (visual @ visual[pick] + row) / 2
        if position < first:
            similar = (joint > 0.8) | (row > 0.8)
            repeated |= similar & ~(previous[pick] & previous)
        covered += np.maximum((joint - 0.70) / 0.30, 0) ** 1.5
        nearest = np.maximum(nearest, row)
        shared = np.maximum(shared, joint)
    return chosen + original[limit:]


def relink(
    keys: list[str],
    prefix: list[int],
    vision: np.ndarray,
    scenes: Mapping[str, Scene],
    links: dict[str, str],
    cancelled: Callable[[], bool] | None,
) -> dict[str, str] | None:
    """Associate each alternative with its earliest match in the revised order."""
    # A match with a leader outside the prefix could never have had a matching
    # leader in it. All those links are therefore unaffected by reordering.
    leaders = {keys[i] for i in prefix}
    result = {k: v for k, v in links.items() if v not in leaders}
    seen = np.zeros(len(keys), dtype=bool)
    for i in prefix:
        if cancelled and cancelled():
            return None
        seen[i] = True
        similarity = vision @ vision[i]
        for j in np.flatnonzero((similarity >= 0.87) & ~seen):
            if _is_burst_pair(similarity[j], scenes[keys[i]], scenes[keys[j]]):
                result.setdefault(keys[j], keys[i])
    return result
