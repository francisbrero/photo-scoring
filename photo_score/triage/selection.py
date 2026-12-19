"""One ranked list for the offline UI, CLI and keeper checks."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

from photo_score.inference.errors import InvalidReview
from photo_score.inference.local import apple, curator
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.groups import (
    FINGERPRINT_VERSION,
    Fingerprint,
    fingerprint,
    group_fingerprints,
)
from photo_score.triage.highlights import highlight_priorities
from photo_score.triage.local import folder_sets

FINGERPRINT_MODEL = "local/visual-groups"
KEEPER_MODES = ("apple", "apple-highlights", "apple-curator", "curator")


def _ranks(scores: dict[str, float]) -> dict[str, float]:
    """Zero-based average rank for ties, increasing with visual appeal."""
    ranked = {}
    for _, tied in groupby(sorted(scores, key=scores.get), scores.get):
        group = list(tied)
        midpoint = len(ranked) + (len(group) - 1) / 2
        ranked.update(dict.fromkeys(group, midpoint))
    return ranked


def blend(vision: dict[str, float], aesthetic: dict[str, float]) -> dict[str, float]:
    """Mix ranks within a collection so the two model scales are comparable."""
    if vision.keys() != aesthetic.keys():
        raise ValueError("Both models must rank the same photos.")
    if len(vision) < 2:
        return dict(vision)
    primary = _ranks(vision)
    secondary = _ranks(aesthetic)
    return {
        key: 25 * (3 * primary[key] + secondary[key]) / (len(vision) - 1)
        for key in vision
    }


def saved_rating(
    image_id: str,
    cache: Cache,
    key: tuple[str, str],
) -> float | None:
    """Read one existing keeper rating. This never loads or runs a model."""
    try:
        previous = cache.get_inference(image_id, *key)
        if previous is None:
            return None
        schema = apple.VisionRating if key[0] == apple.MODEL else curator.Assessment
        return 100 * schema.model_validate(previous.raw_response).score
    except (ValueError, TypeError):
        # A bad cached payload invalidates this prediction only. Never discard
        # the user's sealed choices or convert database I/O errors to misses.
        return None


def _rating(
    record: ImageRecord,
    cache: Cache,
    key: tuple[str, str],
    predictor: Callable[[Path], apple.VisionRating | curator.Assessment],
) -> tuple[float, bool]:
    previous = saved_rating(record.image_id, cache, key)
    if previous is not None:
        return previous, True
    result = predictor(record.file_path)
    record.require_current()
    cache.store_inference(record.image_id, *key, result.model_dump())
    return 100 * result.score, False


def saved_scene(image_id: str, cache: Cache) -> apple.Scene | None:
    """Never infer features while replaying a comparison."""
    try:
        previous = cache.get_inference(image_id, apple.SCENE_MODEL, apple.revision())
        if previous is not None:
            return apple.Scene.model_validate(previous.raw_response)
    except (ValueError, TypeError):
        pass
    return None


def _scene(record: ImageRecord, cache: Cache) -> tuple[apple.Scene, bool]:
    previous = saved_scene(record.image_id, cache)
    if previous is not None:
        return previous, True
    result = apple.scene(record.file_path)
    record.require_current()
    cache.store_inference(
        record.image_id,
        apple.SCENE_MODEL,
        apple.revision(),
        result.model_dump(mode="json"),
    )
    return result, False


def keeper_ratings(
    records: list[ImageRecord],
    cache: Cache,
    assess: Callable[[Path], curator.Assessment] | None = None,
    *,
    mode: str = "curator",
    per_folder: bool = False,
    alternatives: dict[str, str] | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[dict[str, float], int]:
    """Return ratings, or order-only priorities for a travel edit, and cache hits."""
    if mode not in KEEPER_MODES:
        raise ValueError("Choose an offline keeper ranking.")
    predictors = {}
    if mode != "curator":
        predictors["apple"] = ((apple.MODEL, apple.revision()), apple.assess)
    if mode in ("curator", "apple-curator"):
        predictors["curator"] = (
            (curator.MODEL, curator.REVISION),
            assess or curator.Curator().assess,
        )
    native = {}
    ratings = {}
    scenes = {}
    hits = 0
    for index, record in enumerate(records):
        if cancelled and cancelled():
            break
        if progress:
            progress(index, len(records))
        record.require_current()
        try:
            scores = {
                name: _rating(record, cache, key, predictor)
                for name, (key, predictor) in predictors.items()
            }
            scene_hit = True
            if mode == "apple-highlights":
                scenes[record.image_id], scene_hit = _scene(record, cache)
        except InvalidReview:
            continue
        if "apple" in scores:
            native[record.image_id] = scores["apple"][0]
        if "curator" in scores:
            ratings[record.image_id] = scores["curator"][0]
        hits += scene_hit and all(hit for _, hit in scores.values())
    if mode in ("apple-curator", "apple-highlights"):
        combined = {}
        folders = folder_sets(records).values() if per_folder else [records]
        for folder in folders:
            if cancelled and cancelled():
                return {}, hits
            scores = {
                r.image_id: native[r.image_id] for r in folder if r.image_id in native
            }
            if mode == "apple-highlights":
                combined.update(
                    highlight_priorities(
                        scores,
                        {k: scenes[k] for k in scores},
                        cancelled=cancelled,
                        alternatives=alternatives,
                    )
                )
            else:
                combined.update(blend(scores, {k: ratings[k] for k in scores}))
        return combined, hits
    return (native if mode == "apple" else ratings), hits


@dataclass
class Selection:
    ordered: list[ImageRecord]
    ratings: dict[str, float]
    groups: list[list[str]]
    before_grouping: list[str] | None = None


def _fingerprint(record: ImageRecord, cache: Cache) -> Fingerprint | None:
    record.require_current()
    key = (record.image_id, FINGERPRINT_MODEL, FINGERPRINT_VERSION)
    try:
        saved = cache.get_inference(*key)
        if saved is not None and "fingerprint" in saved.raw_response:
            data = saved.raw_response["fingerprint"]
            return Fingerprint.model_validate(data) if data is not None else None
    except (ValueError, TypeError):
        pass  # Recompute only the malformed fingerprint.
    visual = fingerprint(record.file_path)
    record.require_current()
    cache.store_inference(
        *key, {"fingerprint": visual.model_dump() if visual else None}
    )
    return visual


def visual_groups(
    records: list[ImageRecord],
    cache: Cache,
    *,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> list[list[str]]:
    """Build the same groups for every complete ranking of this set."""
    features = {}
    for index, record in enumerate(sorted(records, key=lambda r: r.image_id)):
        if cancelled and cancelled():
            return []
        if progress:
            progress(index, len(records))
        features[record.image_id] = _fingerprint(record, cache)
    return group_fingerprints(features, cancelled=cancelled)


def prioritize_groups(
    order: list[str], groups: list[list[str]]
) -> tuple[list[str], list[list[str]]]:
    """Promote each group's best frame while preserving the original tie order."""
    positions = {key: i for i, key in enumerate(order)}
    stacks = [sorted(group, key=positions.get) for group in groups if len(group) > 1]
    alternatives = {key for group in stacks for key in group[1:]}
    return sorted(order, key=alternatives.__contains__), stacks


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

    Only comparable frames compete. No file is discarded. Use content order for
    ties and grouping so renaming a file cannot change a sealed test's outcome.
    """
    for record in records:
        record.require_current()
    scored = sorted(
        (r for r in records if r.image_id in ratings), key=lambda r: r.image_id
    )
    ordered = sorted(scored, key=lambda r: ratings[r.image_id], reverse=True)
    if not group_similar:
        return Selection(ordered, dict(ratings), [])

    groups = visual_groups(scored, cache, progress=progress, cancelled=cancelled)
    if not groups:
        return Selection([], {}, [])
    by_id = {r.image_id: r for r in ordered}
    original = list(by_id)
    order, stacks = prioritize_groups(original, groups)
    return Selection([by_id[key] for key in order], dict(ratings), stacks, original)
