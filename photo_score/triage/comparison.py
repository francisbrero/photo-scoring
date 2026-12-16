"""Compare complete cached rankings, optionally filling built-in ratings first."""

from collections.abc import Callable, Iterator

from pydantic import BaseModel

from photo_score.config import get_default_config
from photo_score.inference.local import apple, curator
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord, ScoringResult
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import photo_scores, rating
from photo_score.triage.selection import (
    blend,
    keeper_ratings,
    prioritize_groups,
    saved_rating,
    visual_groups,
)


def builtin_methods(primary: str | None = None) -> list[str]:
    """Only methods that need no setup. Skip the active shortlist's own work."""
    methods = []
    if primary != "quick":
        methods.append("Quick estimates")
    if primary not in ("apple", "apple-curator") and apple.available():
        methods.append("Apple Vision")
    return methods


def score_builtin(
    method: str,
    records: list[ImageRecord],
    cache: Cache,
    *,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> None:
    """Populate missing predictions independently of any keeper decisions."""
    if method == "Quick estimates":
        with QuickClient() as client:
            pipeline = ScoringPipeline(get_default_config(), cache, client)
            photo_scores(records, pipeline, progress=progress, cancelled=cancelled)
    elif method == "Apple Vision":
        keeper_ratings(
            records, cache, mode="apple", progress=progress, cancelled=cancelled
        )
    else:
        raise ValueError("Choose a built-in ranking.")


class ComparisonRow(BaseModel):
    method: str
    hits_at_10: int
    hits_at_20: int
    hits_at_30: int
    min_review_for_90: int


def cached_reviews(
    records: list[ImageRecord],
    cache: Cache,
    model: type[QuickClient] | type[QwenLocalClient],
) -> list[ScoringResult] | None:
    """Rebuild the library ratings from a complete, current set of attributes."""
    reducer = ScoringReducer(get_default_config())
    results = []
    for r in records:
        attrs = cache.get_attributes(r.image_id, model.model_name, model.model_version)
        if attrs is None:
            return None
        results.append(reducer.compute_scores(r.image_id, r.relative_path, attrs))
    return results


def saved_scores(
    records: list[ImageRecord], cache: Cache
) -> Iterator[tuple[str, dict[str, float]]]:
    """Never use reference labels or partial caches to construct an order."""
    methods = {
        "Apple Vision": (apple.MODEL, apple.revision()),
        "Curator": (curator.MODEL, curator.REVISION),
    }
    complete = {}
    for name, key in methods.items():
        scores = {}
        for record in records:
            value = saved_rating(record.image_id, cache, key)
            if value is None:
                break
            scores[record.image_id] = value
        else:
            complete[name] = scores
            yield name, scores
    if len(complete) == 2:
        yield (
            "Apple Vision + Curator",
            blend(complete["Apple Vision"], complete["Curator"]),
        )

    technical = None
    for name, client in (("Quick", QuickClient), ("Qwen", QwenLocalClient)):
        reviews = cached_reviews(records, cache, client)
        if reviews is None:
            continue
        for criterion in ("standout", "portfolio"):
            yield (
                f"{name} · {criterion.title()}",
                {r.image_id: rating(r, criterion) for r in reviews},
            )
        if technical is None:
            technical = {r.image_id: rating(r, "quality") for r in reviews}
    if technical is not None:
        yield "Technical quality", technical


def compare_saved(
    records: list[ImageRecord],
    keeper_ids: list[str],
    cache: Cache,
    *,
    group_similar: bool = False,
) -> list[ComparisonRow]:
    """Return only aggregates. Resolve ties by content as in rank_photos."""
    if not keeper_ids:
        raise ValueError("Provide at least one independent keeper.")
    for record in records:
        record.require_current()
    ids = sorted(r.image_id for r in records)
    keepers = set(keeper_ids)
    rows = []
    groups = None
    for name, scores in saved_scores(records, cache):
        order = sorted(ids, key=scores.get, reverse=True)
        if group_similar:
            if groups is None:
                groups = visual_groups(records, cache)
            order, _ = prioritize_groups(order, groups)
        report = evaluate_keepers(ids, keeper_ids, order)
        rows.append(
            ComparisonRow(
                method=name,
                hits_at_10=len(keepers.intersection(order[: len(ids) // 10])),
                hits_at_20=len(keepers.intersection(order[: len(ids) // 5])),
                hits_at_30=report.hits,
                min_review_for_90=report.min_review_for_90,
            )
        )
    return rows
