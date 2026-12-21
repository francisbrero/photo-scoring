"""Learned travel edit from cached features and Apple Vision scene prints."""

from array import array
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from math import exp, expm1, fsum, sqrt
from operator import mul

from photo_score.inference.local import qwen_vision, scene_models, siglip
from photo_score.inference.local.apple import Scene
from photo_score.inference.local.curator import Assessment
from photo_score.triage.opening_ensemble import Opening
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
    return _rank(
        keys,
        scenes,
        scores,
        cosine_rows(clip),
        cosine_rows(vision),
        1.0,
        cancelled,
        alternatives,
    )


Row = Callable[[int], Sequence[float]]


def _inclusion(logits: list[float]) -> list[float]:
    """Estimate how likely each frame is to appear in a short travel essay.

    Solve for the time at which 10% of independent exponential clocks would
    have fired in expectation. This reference length is fixed during training.
    """
    center = fsum(logits) / len(logits)
    rates = [exp(max(-30.0, min(30.0, v - center))) for v in logits]
    low, high = 0.0, 1.0
    target = 0.10 * len(logits)
    while fsum(-expm1(-high * r) for r in rates) < target:
        high *= 2
    for _ in range(32):
        t = (low + high) / 2
        if fsum(-expm1(-t * r) for r in rates) < target:
            low = t
        else:
            high = t
    return [-expm1(-high * r) for r in rates]


def _competition(index: int, row: Sequence[float], chances: list[float]) -> float:
    return sqrt(
        fsum(
            chances[j] * ((s - 0.70) / 0.30) ** 2
            for j, s in enumerate(row)
            if index != j and s > 0.70
        )
    )


@dataclass(frozen=True)
class SiglipWeights:
    """Coefficients for ordinary projections and optional comparisons with similar photos."""

    rating: float
    pooled: Sequence[float]
    block_9: Sequence[float]
    block_18: Sequence[float]
    vision: Sequence[float]
    nearby: tuple[Sequence[float], Sequence[float]] | None = None


def _contrast(
    index: int, row: Sequence[float], ratings: list[float], values: list[float]
) -> float:
    """Difference from a weighted average of other views, excluding this frame."""
    if len(row) == 1:
        return 0.0
    # Subtract the largest log weight before exponentiating. Only a single
    # similarity row is needed, even for large collections.
    logs = [
        s / 0.035 + ratings[i] if index != i else -float("inf")
        for i, s in enumerate(row)
    ]
    peak = max(logs)
    weights = [exp(v - peak) for v in logs]
    return values[index] - fsum(map(mul, weights, values)) / fsum(weights)


def siglip_priorities(
    assessments: Mapping[str, siglip.Assessment],
    scenes: Mapping[str, Scene],
    *,
    cancelled: Callable[[], bool] | None = None,
    alternatives: dict[str, str] | None = None,
    weights: SiglipWeights | None = None,
    qwen: Mapping[str, qwen_vision.Assessment] | None = None,
    scene_features: Mapping[str, scene_models.Assessment] | None = None,
    opening: Opening | None = None,
) -> dict[str, float]:
    """Use the current travel edit unless replaying a frozen linear model."""
    if assessments.keys() != scenes.keys():
        raise ValueError("Each editor candidate needs a SigLIP assessment and a scene.")
    if qwen is not None and (qwen.keys() != scenes.keys() or weights is not None):
        raise ValueError(
            "The combined edit needs Qwen features for every candidate and its own weights."
        )
    if opening is not None and scene_features is None:
        raise ValueError("Five together requires scene coverage.")
    if scene_features is not None and (
        qwen is None or scene_features.keys() != scenes.keys()
    ):
        raise ValueError(
            "Scene coverage needs Qwen and scene features for every candidate."
        )
    keys = sorted(scenes)
    if not keys or (cancelled and cancelled()):
        return {}
    if weights is None:
        from .second_pass import priorities

        if scene_features is not None:
            return priorities(
                keys,
                assessments,
                scenes,
                cancelled,
                alternatives,
                qwen,
                scene_features=scene_features,
                opening=opening,
            )
        return priorities(keys, assessments, scenes, cancelled, alternatives, qwen)
    vision = [array("f", scenes[k].vector()) for k in keys]
    features = ([], [], [])
    for k in keys:
        for block, values in zip(features, assessments[k].vectors(), strict=True):
            block.append(array("f", values))
    ratings = _standardize([100 * assessments[k].score for k in keys])
    logits = [weights.rating * v for v in ratings]
    for block, coeff in zip(
        (*features, vision),
        (weights.pooled, weights.block_9, weights.block_18, weights.vision),
        strict=True,
    ):
        if cancelled and cancelled():
            return {}
        projection = _projection(block, coeff)
        logits = [a + b for a, b in zip(logits, projection, strict=True)]

    visual_row = cosine_rows(features[0])
    vision_row = cosine_rows(vision)
    if weights.nearby:
        # Project before averaging to avoid constructing a vector for every pair.
        for block, rows, coeff in zip(
            (features[0], vision), (visual_row, vision_row), weights.nearby, strict=True
        ):
            if len(block[0]) != len(coeff):
                raise ValueError("Unexpected editor feature size.")
            values = [fsum(map(mul, v, coeff)) for v in block]
            for i in range(len(keys)):
                if cancelled and cancelled():
                    return {}
                logits[i] += _contrast(i, rows(i), ratings, values)
    chances = _inclusion(logits)
    scores = _standardize(logits)
    for i in range(len(keys)):
        if cancelled and cancelled():
            return {}
        scores[i] -= 0.25 * (
            _competition(i, visual_row(i), chances)
            + _competition(i, vision_row(i), chances)
        )
    return _rank(
        keys,
        scenes,
        _standardize(scores),
        visual_row,
        vision_row,
        0.5,
        cancelled,
        alternatives,
        power=1.5 if weights.nearby else 2.0,
    )


def _is_burst_pair(similarity: float, left: Scene, right: Scene) -> bool:
    """A very close match, or similar photos taken up to 30 seconds apart."""
    return similarity >= 0.97 or (
        similarity >= 0.87
        and left.second is not None
        and right.second is not None
        and abs(left.second - right.second) <= 30
    )


def _rank(
    keys: list[str],
    scenes: Mapping[str, Scene],
    scores: list[float],
    visual_row: Row,
    vision_row: Row,
    coverage: float,
    cancelled: Callable[[], bool] | None,
    alternatives: dict[str, str] | None,
    *,
    power: float = 2.0,
    stop_after: int | None = None,
) -> dict[str, float]:
    n = len(keys)
    # Store only two running penalties per candidate, even for large albums.
    covered = [0.0] * n
    nearest = [0.0] * n
    remaining = dict.fromkeys(range(n))
    priorities = {}
    while remaining and (stop_after is None or len(priorities) < stop_after):
        if cancelled and cancelled():
            return {}
        # Stronger duplicate protection in the opening 5% of the edit.
        strength = 6 * min(1.0, (0.05 * n / (len(priorities) + 1)) ** 2)

        def priority(i: int) -> float:
            duplicate = min(1.0, max(0.0, (nearest[i] - 0.86) / 0.10))
            cost = sqrt(covered[i]) if power == 2 else covered[i] ** (1 / power)
            return scores[i] - coverage * cost - strength * duplicate

        pick = max(remaining, key=priority)
        key = keys[pick]
        priorities[key] = float(len(remaining))
        del remaining[pick]
        c = visual_row(pick)
        v = vision_row(pick)
        for i in remaining:
            similarity = (c[i] + v[i]) / 2
            if similarity > 0.70:
                covered[i] += ((similarity - 0.70) / 0.30) ** power
            nearest[i] = max(nearest[i], v[i])
            if alternatives is not None and v[i] >= 0.87:
                if _is_burst_pair(v[i], scenes[key], scenes[keys[i]]):
                    alternatives.setdefault(keys[i], key)
    return priorities
