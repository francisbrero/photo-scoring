"""One ranked list for the offline UI, CLI and keeper checks."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from itertools import groupby
from pathlib import Path

from photo_score.inference.errors import InvalidReview
from photo_score.inference.local import apple, curator, siglip
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.editor import (
    SiglipWeights,
    editor_priorities,
    siglip_priorities,
)
from photo_score.triage.groups import (
    FINGERPRINT_VERSION,
    Fingerprint,
    fingerprint,
    group_fingerprints,
)
from photo_score.triage.highlights import highlight_priorities
from photo_score.triage.local import folder_sets

FINGERPRINT_MODEL = "local/visual-groups"
EDITOR_MODES = ("apple-editor", "apple-siglip")
TRAVEL_MODES = ("apple-highlights", *EDITOR_MODES)
CURATOR_MODES = ("curator", "apple-curator", "apple-editor")
KEEPER_MODES = ("apple", "apple-highlights", "apple-siglip", *CURATOR_MODES)

Prediction = apple.VisionRating | curator.Assessment | siglip.Assessment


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


def saved_prediction(
    image_id: str,
    cache: Cache,
    key: tuple[str, str],
    *,
    require_vector: bool = False,
) -> Prediction | None:
    """Read one prediction. A broken embedding can still have a usable rating."""
    try:
        previous = cache.get_inference(image_id, *key)
        if previous is None:
            return None
        schema = {
            apple.MODEL: apple.VisionRating,
            curator.MODEL: curator.Assessment,
            siglip.MODEL: siglip.Assessment,
        }.get(key[0])
        if schema is None:
            return None
        result = schema.model_validate(previous.raw_response)
        if require_vector and isinstance(result, curator.Assessment):
            result.vector()
        if isinstance(result, siglip.Assessment):
            result.vectors()
        return result
    except (ValueError, TypeError):
        # A bad cached payload invalidates this prediction only. Never discard
        # the user's sealed choices or convert database I/O errors to misses.
        return None


def saved_rating(image_id: str, cache: Cache, key: tuple[str, str]) -> float | None:
    previous = saved_prediction(image_id, cache, key)
    return 100 * previous.score if previous is not None else None


def _prediction(
    record: ImageRecord,
    cache: Cache,
    key: tuple[str, str],
    predictor: Callable[[Path], Prediction],
    *,
    require_vector: bool,
) -> tuple[Prediction, bool]:
    previous = saved_prediction(
        record.image_id, cache, key, require_vector=require_vector
    )
    if previous is not None:
        return previous, True
    result = predictor(record.file_path)
    record.require_current()
    cache.store_inference(record.image_id, *key, result.model_dump())
    return result, False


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
    assess_siglip: Callable[[Path], siglip.Assessment] | None = None,
    siglip_weights: SiglipWeights | None = None,
    per_folder: bool = False,
    alternatives: dict[str, str] | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[dict[str, float], int]:
    """Return ratings, or order-only priorities for a travel edit, and cache hits."""
    if mode not in KEEPER_MODES:
        raise ValueError("Choose an offline keeper ranking.")
    predictors = {}
    if mode in ("apple", "apple-curator", "apple-highlights"):
        predictors["apple"] = ((apple.MODEL, apple.revision()), apple.assess)
    if mode in CURATOR_MODES:
        predictors["curator"] = (
            (curator.MODEL, curator.REVISION),
            assess or curator.Curator().assess,
        )
    if mode == "apple-siglip":
        predictors["siglip"] = (
            (siglip.MODEL, siglip.REVISION),
            assess_siglip or siglip.Siglip().assess,
        )
    native = {}
    ratings = {}
    scenes = {}
    assessments = {}
    hits = 0
    for index, record in enumerate(records):
        if cancelled and cancelled():
            break
        if progress:
            progress(index, len(records))
        record.require_current()
        try:
            scores = {
                name: _prediction(
                    record, cache, key, predictor, require_vector=mode == "apple-editor"
                )
                for name, (key, predictor) in predictors.items()
            }
            scene_hit = True
            if mode in TRAVEL_MODES:
                scenes[record.image_id], scene_hit = _scene(record, cache)
        except InvalidReview:
            continue
        if "apple" in scores:
            native[record.image_id] = 100 * scores["apple"][0].score
        if "curator" in scores:
            result = scores["curator"][0]
            ratings[record.image_id] = 100 * result.score
            if mode == "apple-editor":
                assessments[record.image_id] = result
        if "siglip" in scores:
            assessments[record.image_id] = scores["siglip"][0]
        hits += scene_hit and all(hit for _, hit in scores.values())
    if mode in ("apple-curator", *TRAVEL_MODES):
        combined = {}
        folders = folder_sets(records).values() if per_folder else [records]
        for folder in folders:
            if cancelled and cancelled():
                return {}, hits
            keys = [
                r.image_id
                for r in folder
                if r.image_id in (scenes if mode in TRAVEL_MODES else native)
            ]
            if mode == "apple-curator":
                combined.update(
                    blend({k: native[k] for k in keys}, {k: ratings[k] for k in keys})
                )
            else:
                ranker = {
                    "apple-highlights": highlight_priorities,
                    "apple-editor": editor_priorities,
                    "apple-siglip": partial(siglip_priorities, weights=siglip_weights),
                }[mode]
                values = assessments if mode in EDITOR_MODES else native
                combined.update(
                    ranker(
                        {k: values[k] for k in keys},
                        {k: scenes[k] for k in keys},
                        cancelled=cancelled,
                        alternatives=alternatives,
                    )
                )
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
