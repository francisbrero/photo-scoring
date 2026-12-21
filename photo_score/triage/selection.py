"""One ranked list for the offline UI, CLI and keeper checks."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from itertools import groupby
from pathlib import Path

from photo_score.inference.errors import InvalidReview, ModelNotAvailableError
from photo_score.inference.local import (
    apple,
    curator,
    qwen_vision,
    scene_models,
    siglip,
)
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage import joint_opening, opening_reviews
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
VISUAL_PASS_NAMES = ("SigLIP", "Qwen Vision", "Scene models")
SCENE_MODES = ("apple-scenes", "apple-five")
QWEN_VISION_MODES = ("apple-siglip-qwen", *SCENE_MODES)
SIGLIP_MODES = ("apple-siglip", *QWEN_VISION_MODES)
EDITOR_MODES = ("apple-editor", *SIGLIP_MODES)
TRAVEL_MODES = ("apple-highlights", *EDITOR_MODES)
CURATOR_MODES = ("curator", "apple-curator", "apple-editor")
KEEPER_MODES = ("apple", "apple-highlights", *SIGLIP_MODES, *CURATOR_MODES)

Prediction = (
    apple.VisionRating
    | curator.Assessment
    | siglip.Assessment
    | qwen_vision.Assessment
    | scene_models.Assessment
)
_MISSING = "Some saved reviews are missing or incomplete. Set up the required models and retry."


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
            qwen_vision.MODEL: qwen_vision.Assessment,
            scene_models.MODEL: scene_models.Assessment,
        }.get(key[0])
        if schema is None:
            return None
        result = schema.model_validate(previous.raw_response)
        if require_vector and isinstance(result, curator.Assessment):
            result.vector()
        if isinstance(
            result, (siglip.Assessment, qwen_vision.Assessment, scene_models.Assessment)
        ):
            result.vectors()
        return result
    except (ValueError, TypeError):
        # A bad cached payload invalidates this prediction only. Never discard
        # the user's sealed choices or convert database I/O errors to misses.
        return None


def check_visual_cache(
    records: list[ImageRecord],
    cache: Cache,
    *,
    has_siglip: bool,
    has_qwen: bool,
    has_scene_models: bool = True,
    joint: bool = False,
    per_folder: bool = False,
    cancelled: Callable[[], bool] | None = None,
) -> None:
    """Check absent models before starting any potentially long inference pass."""
    detailed = (
        opening_reviews.eligible(records, per_folder)
        if joint and not has_scene_models
        else set()
    )
    for installed, name, model in zip(
        (has_siglip, has_qwen, has_scene_models),
        VISUAL_PASS_NAMES,
        (siglip, qwen_vision, scene_models),
        strict=True,
    ):
        if installed:
            continue
        key = (model.MODEL, model.REVISION)
        for record in records:
            if cancelled and cancelled():
                return
            if saved_prediction(record.image_id, cache, key) is None:
                raise ModelNotAvailableError(
                    f"Some saved {name} reviews are missing or incomplete. "
                    f"Set up {name} and retry."
                )
            if (
                model is scene_models
                and record.image_id in detailed
                and opening_reviews.saved(cache, record.image_id) is None
            ):
                raise ModelNotAvailableError(
                    "Five together needs more scene details. Set up Scene models and retry, "
                    "or choose Scene coverage."
                )


def saved_rating(image_id: str, cache: Cache, key: tuple[str, str]) -> float | None:
    previous = saved_prediction(image_id, cache, key)
    if previous is None or isinstance(
        previous, (qwen_vision.Assessment, scene_models.Assessment)
    ):
        return None
    return 100 * previous.score


def _prediction(
    record: ImageRecord,
    cache: Cache,
    key: tuple[str, str],
    predictor: Callable[[Path], Prediction],
    *,
    require_vector: bool,
    saved_only: bool,
) -> tuple[Prediction, bool]:
    previous = saved_prediction(
        record.image_id, cache, key, require_vector=require_vector
    )
    if previous is not None:
        return previous, True
    if saved_only:
        raise ModelNotAvailableError(_MISSING)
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


def scene_prediction(
    record: ImageRecord, cache: Cache, *, saved_only: bool
) -> tuple[apple.Scene, bool]:
    """Read or calculate one Apple feature print, independently of the rating."""
    previous = saved_scene(record.image_id, cache)
    if previous is not None:
        return previous, True
    if saved_only:
        raise ModelNotAvailableError(_MISSING)
    result = apple.scene(record.file_path)
    record.require_current()
    cache.store_inference(
        record.image_id,
        apple.SCENE_MODEL,
        apple.revision(),
        result.model_dump(mode="json"),
    )
    return result, False


def _visual_predictor(
    factory: Callable[
        [], siglip.Siglip | qwen_vision.QwenVision | scene_models.SceneModels
    ],
) -> Callable[[Path], Prediction]:
    """Create the local encoder only on the first cache miss in this pass."""
    model = None

    def predict(path: Path) -> Prediction:
        nonlocal model
        if model is None:
            model = factory()
        return model.assess(path)

    return predict


def keeper_ratings(
    records: list[ImageRecord],
    cache: Cache,
    assess: Callable[[Path], curator.Assessment] | None = None,
    *,
    mode: str = "curator",
    assess_siglip: Callable[[Path], siglip.Assessment] | None = None,
    assess_qwen_vision: Callable[[Path], qwen_vision.Assessment] | None = None,
    assess_scene_models: Callable[[Path], scene_models.Assessment] | None = None,
    assess_scene_stages: opening_reviews.Assess | None = None,
    saved_only: bool = False,
    siglip_weights: SiglipWeights | None = None,
    per_folder: bool = False,
    alternatives: dict[str, str] | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> tuple[dict[str, float], int]:
    """Return ratings, or order-only priorities for a travel edit, and cache hits."""
    if mode not in KEEPER_MODES:
        raise ValueError("Choose an offline keeper ranking.")
    combined_edit = mode in QWEN_VISION_MODES
    if combined_edit and siglip_weights is not None:
        raise ValueError("The combined edit requires its own weights.")
    qwen = {}
    scene_features = {}
    detailed = (
        opening_reviews.eligible(records, per_folder) if mode == "apple-five" else set()
    )
    extra_passes = []
    if combined_edit:
        extra_passes.append(
            (qwen_vision, assess_qwen_vision, qwen_vision.QwenVision, qwen)
        )
    if mode in SCENE_MODES:
        extra_passes.append(
            (
                scene_models,
                assess_scene_models,
                scene_models.SceneModels,
                scene_features,
            )
        )
    total = len(records) * (1 + len(extra_passes))
    predictors = {}
    if mode in ("apple", "apple-curator", "apple-highlights"):
        predictors["apple"] = ((apple.MODEL, apple.revision()), apple.assess)
    if mode in CURATOR_MODES:
        predictors["curator"] = (
            (curator.MODEL, curator.REVISION),
            assess or curator.Curator().assess,
        )
    if mode in SIGLIP_MODES:
        predictors["siglip"] = (
            (siglip.MODEL, siglip.REVISION),
            assess_siglip or _visual_predictor(siglip.Siglip),
        )
    native = {}
    ratings = {}
    scenes = {}
    assessments = {}
    cached = set()
    for index, record in enumerate(records):
        if cancelled and cancelled():
            if combined_edit:
                return {}, 0
            break
        if progress:
            progress(index, total)
        record.require_current()
        try:
            scores = {
                name: _prediction(
                    record,
                    cache,
                    key,
                    predictor,
                    require_vector=mode == "apple-editor",
                    saved_only=saved_only,
                )
                for name, (key, predictor) in predictors.items()
            }
            scene_hit = True
            if mode in TRAVEL_MODES:
                scenes[record.image_id], scene_hit = scene_prediction(
                    record, cache, saved_only=saved_only
                )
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
        if scene_hit and all(hit for _, hit in scores.values()):
            cached.add(record.image_id)
    # Release each CLI encoder before loading the next set of GPU weights.
    # The desktop does the equivalent with separate worker processes.
    predictors.clear()
    for phase, (model, assessor, factory, features) in enumerate(extra_passes, 1):
        # A mixed batch can include small folders using only the ordinary
        # features. Share a single lazy encoder across those two calls.
        with_stages = None
        if model is scene_models and detailed:
            encoder = scene_models.SceneModels()
            predict = assessor or encoder.assess
            with_stages = assess_scene_stages or encoder.assess_with_stages
            del encoder
        else:
            predict = assessor or _visual_predictor(factory)
        pair = (model.MODEL, model.REVISION)
        for index, record in enumerate(records, phase * len(records)):
            if cancelled and cancelled():
                hits = (
                    len(features.keys() & cached) if phase == len(extra_passes) else 0
                )
                return {}, hits
            if progress:
                progress(index, total)
            key = record.image_id
            if key not in scenes:
                continue
            record.require_current()
            try:
                if with_stages is not None and key in detailed:
                    features[key], hit = opening_reviews.predict(
                        record,
                        cache,
                        saved_prediction(key, cache, pair),
                        with_stages,
                        saved_only=saved_only,
                    )
                else:
                    features[key], hit = _prediction(
                        record,
                        cache,
                        pair,
                        predict,
                        require_vector=False,
                        saved_only=saved_only,
                    )
            except InvalidReview:
                # Never silently fill a missing result with a different edit.
                del scenes[key]
                cached.discard(key)
                continue
            if not hit:
                cached.discard(key)
        del predict, with_stages
    hits = len(cached)
    if mode in ("apple-curator", *TRAVEL_MODES):
        combined = {}
        # A cancelled last folder must not publish the earlier folders' links.
        links = alternatives.copy() if alternatives is not None else None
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
                if mode in SIGLIP_MODES:
                    ranker = partial(
                        siglip_priorities,
                        weights=siglip_weights,
                        qwen={k: qwen[k] for k in keys} if combined_edit else None,
                        scene_features={k: scene_features[k] for k in keys}
                        if mode in SCENE_MODES
                        else None,
                        opening=opening_reviews.opening(cache)
                        if detailed and joint_opening.pool_size(len(keys))
                        else None,
                    )
                else:
                    ranker = (
                        editor_priorities
                        if mode == "apple-editor"
                        else highlight_priorities
                    )
                values = assessments if mode in EDITOR_MODES else native
                ranked = ranker(
                    {k: values[k] for k in keys},
                    {k: scenes[k] for k in keys},
                    cancelled=cancelled,
                    alternatives=links,
                )
                if keys and not ranked:
                    return {}, hits
                combined.update(ranked)
        if alternatives is not None and links:
            alternatives.update(links)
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
