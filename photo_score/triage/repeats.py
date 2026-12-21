"""Offer comparisons within a displayed shortlist. Never change its ranking."""

from dataclasses import dataclass

import numpy as np

from photo_score.inference.errors import ModelNotAvailableError
from photo_score.inference.local import qwen_vision, scene_models, siglip
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage import selection


@dataclass(frozen=True)
class Rule:
    cutoff: float
    intercept: float
    weights: tuple[float, ...]


# Frozen before the 96-trip check in evals/selection/REPEATS.md.
RULES = {
    "apple": Rule(1.6, -12.692598384355257, (17.611068471917676,)),
    "apple-scenes": Rule(
        1.55,
        -130.09312265966852,
        (
            1.3431864142101684,
            3.5610011967912616,
            0.5656386727306494,
            116.98254866479564,
            10.472404153205394,
            3.2329811997216567,
        ),
    ),
}

RULES["apple-five"] = RULES["apple-scenes"]
_LIMIT = 5


def _features(record: ImageRecord, cache: Cache, mode: str, saved_only: bool) -> tuple:
    record.require_current()
    try:
        scene, _ = selection.scene_prediction(
            record, cache, saved_only=saved_only or mode in selection.SCENE_MODES
        )
    except ModelNotAvailableError as exc:
        if mode == "apple" and saved_only:
            raise ModelNotAvailableError(
                "Some scene details are missing. Run Apple Vision without "
                "saved reviews only to compare these picks."
            ) from exc
        raise
    if mode == "apple":
        return (scene.vector(),)

    # Scene coverage has already made every measurement needed for comparison.
    pooled, qwen, extra = (
        selection.saved_prediction(record.image_id, cache, (m.MODEL, m.REVISION))
        for m in (siglip, qwen_vision, scene_models)
    )
    if not (
        isinstance(pooled, siglip.Assessment)
        and isinstance(qwen, qwen_vision.Assessment)
        and isinstance(extra, scene_models.Assessment)
    ):
        raise ModelNotAvailableError(
            "Some scene details are missing. Run Scene coverage again to compare these picks."
        )
    first, _, third = qwen.vectors()
    return pooled.vectors()[0], scene.vector(), first, third, *extra.vectors()


def _views(
    picks: list[ImageRecord], cache: Cache, mode: str, saved_only: bool
) -> list[np.ndarray]:
    matrices = []
    for i, record in enumerate(picks):
        vectors = _features(record, cache, mode, saved_only)
        if i == 0:
            matrices = [np.empty((len(picks), len(v)), np.float32) for v in vectors]
        for matrix, vector in zip(matrices, vectors, strict=True):
            matrix[i] = vector
    # Match the four original normalized views, then form all cosines in
    # double precision. PE-Core and FGAesQ already supply unit vectors.
    for i, matrix in enumerate(matrices):
        if i < 4:
            matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
        wide = matrix.astype(np.float64)
        wide /= np.linalg.norm(wide, axis=1, keepdims=True)
        matrices[i] = wide
    return matrices


def _matches(views: list[np.ndarray], rule: Rule) -> list[tuple[int, int]]:
    """Find up to five disjoint pairs, using ranks to break ties."""
    n = len(views[0])
    candidates = []
    for start in range(0, n, 64):
        stop = min(start + 64, n)
        scores = np.zeros((stop - start, n - start))
        for matrix, weight in zip(views, rule.weights, strict=True):
            cosines = matrix[start:stop] @ matrix[start:].T
            scores += weight * cosines.astype(np.float16).astype(np.float64)
        scores += rule.intercept
        for offset, row in enumerate(scores):
            cols = np.flatnonzero(row[offset + 1 :] >= rule.cutoff) + offset + 1
            # At most eight other endpoints can be taken before pair five.
            # Keeping the best nine later partners per row is sufficient.
            best = np.argsort(-row[cols], kind="stable")[: 2 * _LIMIT - 1]
            candidates.extend(
                (-row[j], start + offset, start + int(j)) for j in cols[best]
            )
    result = []
    used = set()
    for _, i, j in sorted(candidates):
        if i in used or j in used:
            continue
        result.append((i, j))
        used.update((i, j))
        if len(result) == _LIMIT:
            break
    return result


def compare_picks(
    picks: list[ImageRecord], cache: Cache, *, mode: str, saved_only: bool
) -> list[tuple[str, str]]:
    """Use only the original picks in rank order from a single collection."""
    if mode not in RULES:
        raise ValueError(
            "Compare similar picks requires Apple Vision, Scene coverage or Five together."
        )
    ids = [r.image_id for r in picks]
    if len(set(ids)) != len(ids):
        raise ValueError("Expected distinct picks in one shortlist.")
    if len(ids) < 2:
        return []
    matches = _matches(_views(picks, cache, mode, saved_only), RULES[mode])
    for record in picks:
        record.require_current()
    return [(ids[i], ids[j]) for i, j in matches]
