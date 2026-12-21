"""Extra measurements for Five together. Ordinary scene edits never require them."""

from collections.abc import Callable
from functools import partial
from pathlib import Path

from photo_score.inference.errors import ModelNotAvailableError
from photo_score.inference.local import scene_models, scene_stages
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord

from . import joint_opening, opening_ensemble
from .local import folder_sets

Assess = Callable[[Path], tuple[scene_models.Assessment, scene_stages.Assessment]]
_PAIR = (scene_stages.MODEL, scene_stages.REVISION)
_MISSING = (
    "Some saved reviews are missing scene details for Five together. "
    "Start a new Five together run or choose Scene coverage."
)


def eligible(records: list[ImageRecord], per_folder: bool) -> set[str]:
    """Only folders with a choice of more than five photos need extra work."""
    groups = folder_sets(records).values() if per_folder else [records]
    return {
        r.image_id
        for group in groups
        if joint_opening.pool_size(len(group))
        for r in group
    }


def saved(cache: Cache, key: str) -> scene_stages.Assessment | None:
    try:
        row = cache.get_inference(key, *_PAIR)
        return scene_stages.Assessment.model_validate(row.raw_response) if row else None
    except (ValueError, TypeError):
        return None


def require(cache: Cache, key: str) -> scene_stages.Assessment:
    value = saved(cache, key)
    if value is None:
        raise ModelNotAvailableError(_MISSING)
    return value


def opening(cache: Cache) -> opening_ensemble.Opening:
    """Read each large record on demand, after sampling the current folder."""
    return opening_ensemble.Opening(
        opening_ensemble.load(opening_ensemble.WEIGHTS), partial(require, cache)
    )


def predict(
    record: ImageRecord,
    cache: Cache,
    regular: scene_models.Assessment | None,
    assess: Assess,
    *,
    saved_only: bool,
) -> tuple[scene_models.Assessment, bool]:
    """Reuse an ordinary scene review and write only the missing records."""
    key = record.image_id
    detail = saved(cache, key)
    if regular is not None and detail is not None:
        return regular, True
    if saved_only:
        raise ModelNotAvailableError(_MISSING)
    base, extra = assess(record.file_path)
    record.require_current()
    if regular is None:
        cache.store_inference(
            key, scene_models.MODEL, scene_models.REVISION, base.model_dump()
        )
    if detail is None:
        cache.store_inference(key, *_PAIR, extra.model_dump())
    return regular or base, False
