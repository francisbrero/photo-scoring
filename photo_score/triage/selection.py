"""One ranked list for the offline UI, CLI and keeper checks."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from photo_score.inference.errors import InvalidReview
from photo_score.inference.local.curator import MODEL, REVISION, Assessment
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.groups import (
    FINGERPRINT_VERSION,
    Fingerprint,
    fingerprint,
    group_fingerprints,
)

FINGERPRINT_MODEL = "local/visual-groups"


def curator_ratings(
    records: list[ImageRecord],
    cache: Cache,
    assess: Callable[[Path], Assessment],
    *,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[dict[str, float], int]:
    """Score only cache misses, keeping every valid result across cancellation."""
    ratings = {}
    hits = 0
    for index, record in enumerate(records):
        if cancelled and cancelled():
            break
        if progress:
            progress(index, len(records))
        record.require_current()
        key = (record.image_id, MODEL, REVISION)
        previous = cache.get_inference(*key)
        if previous is not None:
            result = Assessment.model_validate(previous.raw_response)
            hits += 1
        else:
            try:
                result = assess(record.file_path)
            except InvalidReview:
                continue
            record.require_current()
            cache.store_inference(*key, result.model_dump())
        ratings[record.image_id] = 100 * result.score
    return ratings, hits


@dataclass
class Selection:
    ordered: list[ImageRecord]
    ratings: dict[str, float]
    groups: list[list[str]]


def _fingerprint(record: ImageRecord, cache: Cache) -> Fingerprint | None:
    record.require_current()
    key = (record.image_id, FINGERPRINT_MODEL, FINGERPRINT_VERSION)
    saved = cache.get_inference(*key)
    if saved is not None:
        data = saved.raw_response.get("fingerprint")
        return Fingerprint.model_validate(data) if data else None
    visual = fingerprint(record.file_path)
    record.require_current()
    cache.store_inference(
        *key, {"fingerprint": visual.model_dump() if visual else None}
    )
    return visual


def rank_photos(
    records: list[ImageRecord],
    ratings: Mapping[str, float],
    cache: Cache,
    *,
    group_similar: bool = False,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> Selection:
    """Choose one representative per group first, then fill by original rating.

    Only comparable frames compete. No file is discarded. Equal ratings use
    stable discovery order. The caller applies its budget to this full order.
    """
    for record in records:
        record.require_current()
    scored = [r for r in records if r.image_id in ratings]
    ordered = sorted(scored, key=lambda r: ratings[r.image_id], reverse=True)
    if not group_similar:
        return Selection(ordered, dict(ratings), [])

    features = {}
    for index, record in enumerate(scored):
        if cancelled and cancelled():
            return Selection([], {}, [])
        if progress:
            progress(index, len(scored))
        features[record.image_id] = _fingerprint(record, cache)
    groups = group_fingerprints(features, cancelled=cancelled)
    if not groups:
        return Selection([], {}, [])

    positions = {r.image_id: i for i, r in enumerate(ordered)}
    stacks = [sorted(group, key=positions.get) for group in groups if len(group) > 1]
    alternatives = {key for group in stacks for key in group[1:]}
    ordered.sort(key=lambda r: r.image_id in alternatives)
    return Selection(ordered, dict(ratings), stacks)
