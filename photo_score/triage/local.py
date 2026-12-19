"""On-device shortlisting shared by the desktop, CLI and ranking evaluations."""

import logging
from collections.abc import Callable, Iterable
from pathlib import Path

from PIL import Image

from photo_score.config import get_default_config
from photo_score.inference.errors import InvalidReview
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.models import ImageRecord, ScoringResult

CRITERIA = ("standout", "quality", "portfolio")
logger = logging.getLogger(__name__)


def unique_photos(
    records: Iterable[ImageRecord], *, separate_folders: bool = False
) -> list[ImageRecord]:
    """Keep the first path for each distinct file, in discovery order."""
    unique: dict[str, ImageRecord] = {}
    for record in records:
        first = unique.setdefault(record.image_id, record)
        if (
            separate_folders
            and first is not record
            and Path(first.relative_path).parent != Path(record.relative_path).parent
        ):
            raise ValueError(
                "The same photo appears in more than one folder. "
                "Choose disjoint shoots or rank them as one collection."
            )
    return list(unique.values())


def folder_sets(records: list[ImageRecord]) -> dict[str, list[ImageRecord]]:
    """Partition distinct originals by their immediate containing directory."""
    folders: dict[str, list[ImageRecord]] = {}
    for record in records:
        name = str(Path(record.relative_path).parent)
        folders.setdefault(name, []).append(record)
    return dict(sorted(folders.items()))


def photo_scores(
    records: list[ImageRecord],
    pipeline: ScoringPipeline,
    *,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> list[ScoringResult]:
    """Reuse a completed review across all three shortlisting criteria."""
    results = []
    for index, record in enumerate(records):
        if cancelled and cancelled():
            break
        if progress:
            progress(index, len(records))
        try:
            result = pipeline.process(record)
        except (
            OSError,
            ValueError,
            Image.DecompressionBombError,
            InvalidReview,
        ) as exc:
            logger.warning("Skipping photo %d (%s)", index + 1, type(exc).__name__)
            continue
        if result is not None:
            results.append(result)
    return results


def rating(result: ScoringResult, criteria: str) -> float:
    """Return the chosen rating on the same 0–100 scale as the review UI."""
    if criteria == "standout":
        return round(result.aesthetic_score * 100, 2)
    if criteria == "quality":
        return round(result.technical_score * 100, 2)
    if criteria == "portfolio":
        return result.final_score
    raise ValueError(f"Choose one of {', '.join(CRITERIA)} for local triage.")


def ratings_from_reviews(
    results: list[ScoringResult], criteria: str, aesthetic_weight: int | None = None
) -> dict[str, float]:
    """Apply the same library mix to new and cached reviews."""
    if aesthetic_weight is not None and criteria != "portfolio":
        raise ValueError("Choose Portfolio to change the weight.")
    if aesthetic_weight is None or aesthetic_weight == 60:
        return {r.image_id: rating(r, criteria) for r in results}
    reducer = ScoringReducer(get_default_config())
    return {
        r.image_id: reducer.weighted_score(r.attributes, aesthetic_weight)
        for r in results
    }


def review_ratings(
    records: list[ImageRecord],
    pipeline: ScoringPipeline,
    criteria: str,
    *,
    aesthetic_weight: int | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    note: Callable[[str], None] | None = None,
) -> dict[str, float]:
    """Keep pixel-only technical scores independent of critique failures."""
    scored = photo_scores(records, pipeline, progress=progress, cancelled=cancelled)
    ratings = ratings_from_reviews(scored, criteria, aesthetic_weight)
    if (
        criteria == "quality"
        and pipeline.name == QwenLocalClient.model_name
        and len(ratings) < len(records)
        and not (cancelled and cancelled())
    ):
        # Both clients measure the same upright 512px preview. Retry only
        # the missing measurements, under Quick's own cache key. A failed
        # critique never becomes a Qwen review or a visual rating.
        missing = [r for r in records if r.image_id not in ratings]
        pixels = ScoringPipeline(get_default_config(), pipeline.cache, QuickClient())
        recovered = photo_scores(missing, pixels, cancelled=cancelled)
        ratings.update({r.image_id: rating(r, "quality") for r in recovered})
        if recovered and note:
            note(
                f"Qwen could not critique {len(recovered)} "
                f"{'photo' if len(recovered) == 1 else 'photos'}. "
                "The technical ranking still includes their pixel measurements."
            )
    return ratings


def shortlist(
    results: list[ScoringResult], criteria: str, target: int
) -> list[ScoringResult]:
    """Reproduce the original file-order benchmark, including its tie rule."""
    if target < 1:
        raise ValueError("Choose at least one photo.")
    return sorted(results, key=lambda row: rating(row, criteria), reverse=True)[:target]
