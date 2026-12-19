"""Learned travel edit from cached Curator and Apple Vision representations."""

from array import array
from collections.abc import Callable, Mapping, Sequence
from math import fsum, sqrt
from operator import mul

from photo_score.inference.local.apple import Scene
from photo_score.inference.local.curator import Assessment
from photo_score.triage.similarity import cosine_rows


def _standardize(values: list[float]) -> list[float]:
    mean = fsum(values) / len(values)
    centered = [v - mean for v in values]
    scale = sqrt(fsum(v * v for v in centered) / len(values))
    return [v / max(1e-8, scale) for v in centered]


def _projection(vectors: list[array], weights: Sequence[float]) -> list[float]:
    """Project a centered block scaled by its RMS distance to the trip mean."""
    if len(weights) != len(vectors[0]):
        raise ValueError("Unexpected editor feature size.")
    n = len(vectors)
    center = [fsum(column) / n for column in zip(*vectors, strict=True)]
    scale = sqrt(
        fsum(
            sum((v - m) ** 2 for v, m in zip(row, center, strict=True))
            for row in vectors
        )
        / n
    )
    offset = fsum(map(mul, center, weights))
    return [
        (fsum(map(mul, row, weights)) - offset) / max(scale, 1e-6) for row in vectors
    ]


def editor_priorities(
    assessments: Mapping[str, Assessment],
    scenes: Mapping[str, Scene],
    *,
    cancelled: Callable[[], bool] | None = None,
    alternatives: dict[str, str] | None = None,
) -> dict[str, float]:
    """Order all photos. No reference, requested length or camera clock affects rank."""
    from photo_score.triage._editor_weights import CLIP, RATING, VISION

    if assessments.keys() != scenes.keys():
        raise ValueError(
            "Each editor candidate needs a Curator assessment and a scene."
        )
    keys = sorted(scenes)
    n = len(keys)
    if not n or (cancelled and cancelled()):
        return {}
    clip = [array("f", assessments[k].vector()) for k in keys]
    vision = [array("f", scenes[k].vector()) for k in keys]
    ratings = _standardize([100 * assessments[k].score for k in keys])
    scores = _standardize(
        [
            RATING * score + c + v
            for score, c, v in zip(
                ratings,
                _projection(clip, CLIP),
                _projection(vision, VISION),
                strict=True,
            )
        ]
    )
    clip_row = cosine_rows(clip)
    vision_row = cosine_rows(vision)
    # Store only two running penalties per candidate, even for large albums.
    covered = [0.0] * n
    nearest = [0.0] * n
    remaining = dict.fromkeys(range(n))
    priorities = {}
    while remaining:
        if cancelled and cancelled():
            return {}
        # Stronger duplicate protection in the opening 5% of the edit.
        strength = 6 * min(1.0, (0.05 * n / (len(priorities) + 1)) ** 2)

        def priority(i: int) -> float:
            duplicate = min(1.0, max(0.0, (nearest[i] - 0.86) / 0.10))
            return scores[i] - sqrt(covered[i]) - strength * duplicate

        pick = max(remaining, key=priority)
        key = keys[pick]
        priorities[key] = float(len(remaining))
        del remaining[pick]
        c = clip_row(pick)
        v = vision_row(pick)
        for i in remaining:
            similarity = (c[i] + v[i]) / 2
            if similarity > 0.70:
                covered[i] += ((similarity - 0.70) / 0.30) ** 2
            nearest[i] = max(nearest[i], v[i])
            if alternatives is not None and v[i] >= 0.87:
                t1, t2 = scenes[key].second, scenes[keys[i]].second
                if v[i] >= 0.97 or (
                    t1 is not None and t2 is not None and abs(t1 - t2) <= 30
                ):
                    alternatives.setdefault(keys[i], key)
    return priorities
