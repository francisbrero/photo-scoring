"""An offline, collection-relative order for a short travel edit."""

from array import array
from collections.abc import Callable, Mapping
from math import log1p, log2

from photo_score.inference.local.apple import Scene
from photo_score.triage.similarity import cosine_rows

# A close pair costs up to 50 points on the 0–100 aesthetics scale.
# Discount gradually so similar landscapes can still earn separate slots.
SIMILARITY_FLOOR = 0.80


def _similarity(cosine: float) -> float:
    if cosine <= SIMILARITY_FLOOR:
        return 0.0
    return min(1.0, (cosine - SIMILARITY_FLOOR) / (1 - SIMILARITY_FLOOR))


def highlight_priorities(
    ratings: Mapping[str, float],
    scenes: Mapping[str, Scene],
    *,
    cancelled: Callable[[], bool] | None = None,
    alternatives: dict[str, str] | None = None,
) -> dict[str, float]:
    """Return ordinal priorities, never individual photo scores.

    The cutoff and any reference picks are deliberately absent. Every budget
    uses a prefix of one deterministic order, including when a user expands it.
    Optionally link a later take to its earliest directly matching frame.
    """
    if ratings.keys() != scenes.keys():
        raise ValueError("Each highlight candidate needs a rating and a scene.")
    keys = sorted(ratings)
    if not keys:
        return {}
    cosines = cosine_rows([array("f", scenes[k].vector()) for k in keys])
    times = [scenes[k].second for k in keys]
    days = [t // 86400 if t is not None else None for t in times]

    # Repeated compositions suggest interest in a subject. Give its best
    # representative a small, bounded lift, even in a very long burst.
    support = [0.0] * len(keys)
    for i in range(len(keys)):
        if cancelled and cancelled():
            return {}
        row = cosines(i)
        for j in range(i):
            if days[i] == days[j] and row[j] > SIMILARITY_FLOOR:
                similarity = _similarity(row[j])
                support[i] += similarity
                support[j] += similarity
    appeal = [ratings[k] for k in keys]
    interest = [
        5 * scenes[k].people + 6 * log1p(min(5, support[i]) / 2)
        for i, k in enumerate(keys)
    ]

    # Use the closest prior match, so one burst cannot pile up penalties.
    repeated = [0.0] * len(keys)
    burst = [0.0] * len(keys)
    recent = [0.0] * len(keys)
    seen = dict.fromkeys(days, 0)
    costs = dict.fromkeys(days, 0.0)
    remaining = dict.fromkeys(range(len(keys)))
    priorities = {}
    opening = max(2.0, len(keys) / 20)
    while remaining:
        if cancelled and cancelled():
            return {}
        # Preserve the short edit. Then let strong takes return even on days
        # already represented. Fade the bonuses too, so a busy day or repeated
        # subject cannot systematically crowd out the rest of the shoot.
        variety = min(1.0, opening / (len(priorities) + 1))
        influence = variety * variety

        def priority(i: int) -> float:
            overlap = max(burst[i], variety * repeated[i])
            adjustment = interest[i] - costs[days[i]] - 50 * overlap - 8 * recent[i]
            return appeal[i] + influence * adjustment

        pick = max(remaining, key=priority)
        priorities[keys[pick]] = float(len(remaining))
        del remaining[pick]
        day = days[pick]
        seen[day] += 1
        costs[day] = 12 * log2(seen[day] + 1)
        when = times[pick]
        row = cosines(pick)
        for i in remaining:
            similarity = _similarity(row[i])
            repeated[i] = max(repeated[i], similarity)
            other = times[i]
            close = row[i] >= 0.97
            if when is not None and other is not None:
                gap = abs(other - when)
                close = gap <= 30 and row[i] >= 0.87
                proximity = 1 - gap / 300
                recent[i] = max(recent[i], proximity)
                burst[i] = max(burst[i], proximity * similarity)
            if close and alternatives is not None:
                alternatives.setdefault(keys[i], keys[pick])
    return priorities
