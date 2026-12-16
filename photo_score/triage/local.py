"""On-device shortlisting shared by the desktop, CLI and ranking evaluations."""

import logging
from collections.abc import Callable, Iterable

from PIL import Image

from photo_score.inference.errors import InvalidReview
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.storage.models import ImageRecord, ScoringResult

CRITERIA = ("standout", "quality", "portfolio")
logger = logging.getLogger(__name__)


def unique_photos(records: Iterable[ImageRecord]) -> list[ImageRecord]:
    """Keep the first path for each distinct file, in discovery order."""
    unique: dict[str, ImageRecord] = {}
    for record in records:
        unique.setdefault(record.image_id, record)
    return list(unique.values())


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


def shortlist(
    results: list[ScoringResult], criteria: str, target: int
) -> list[ScoringResult]:
    """Reproduce the original file-order benchmark, including its tie rule."""
    if target < 1:
        raise ValueError("Choose at least one photo.")
    return sorted(results, key=lambda row: rating(row, criteria), reverse=True)[:target]
