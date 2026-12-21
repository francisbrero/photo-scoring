"""Compare complete cached rankings, optionally filling offline ratings first."""

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel

from photo_score.config import get_default_config
from photo_score.inference.base import ReviewClient
from photo_score.inference.errors import ModelNotAvailableError
from photo_score.inference.factory import create_inference_client
from photo_score.inference.local import (
    apple,
    curator,
    qwen_vision,
    scene_models,
    siglip,
)
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.scoring.pipeline import ScoringPipeline, saved_attributes
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord, ScoringResult
from photo_score.triage import joint_opening, opening_reviews
from photo_score.triage.editor import editor_priorities, siglip_priorities
from photo_score.triage.highlights import highlight_priorities
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import photo_scores, rating
from photo_score.triage.selection import (
    CURATOR_MODES,
    blend,
    keeper_ratings,
    prioritize_groups,
    saved_prediction,
    saved_scene,
    visual_groups,
)

RANKERS = {
    "apple": "Apple Vision",
    "apple-highlights": "Travel highlights",
    "apple-editor": "Travel editor",
    "apple-siglip": "Travel editor · SigLIP",
    "apple-siglip-qwen": "Travel editor · SigLIP + Qwen",
    "apple-scenes": "Travel editor · Scene coverage",
    "apple-five": "Travel editor · Five together",
    "curator": "Curator",
    "apple-curator": "Apple Vision + Curator",
}


def ranking_name(mode: str, criteria: str) -> str:
    """Use one name for each offline order in both the shortlist and table."""
    if mode == "library":
        return criteria  # Canonical name from the desktop's verified score snapshot.
    if mode in RANKERS:
        return RANKERS[mode]
    client = {"quick": "Quick", "local": "Qwen"}[mode]
    if criteria == "quality":
        return "Technical quality"
    return f"{client} · {criteria.title()}"


def library_name(backend: str, weight: int) -> str:
    """Keep the CLI and desktop identities identical for the same slider mix."""
    if weight == 60 and backend in ("quick", "local"):
        return ranking_name(backend, "portfolio")
    name = {
        "quick": "Local estimate",
        "local": "Qwen",
        "openrouter": "OpenRouter",
        "cloud": "Cloud AI",
    }[backend]
    return f"Library · {name} · {weight}% aesthetic"


def primary_hash(
    mode: str, criteria: str, grouped: bool, target: int, ordered: list[ImageRecord]
) -> bytes:
    """Bind the primary test to one method, budget and actual full order."""
    data = (
        ranking_name(mode, criteria),
        grouped,
        target,
        [r.image_id for r in ordered],
    )
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).digest()


def comparison_methods(
    primary: str | None = None,
    *,
    include_builtins: bool = False,
    include_curator: bool = False,
    include_qwen: bool = False,
) -> list[str]:
    """Skip the primary's own work. Neither optional model runs by default."""
    methods = []
    if include_builtins and primary != "quick":
        methods.append("Quick estimates")
    if (
        include_builtins
        and primary not in ("apple", "apple-curator", "apple-highlights")
        and apple.available()
    ):
        methods.append("Apple Vision")
    if include_curator and primary not in CURATOR_MODES:
        methods.append("Curator")
    if include_qwen and primary != "local":
        methods.append("Qwen")
    return methods


def score_comparison(
    method: str,
    records: list[ImageRecord],
    cache: Cache,
    *,
    assess_curator: Callable[[Path], curator.Assessment] | None = None,
    qwen: ReviewClient | None = None,
    progress: Callable[[int, int], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> int:
    """Populate ratings without using answers. Return how many were skipped."""
    if cancelled and cancelled():
        return 0
    if method in ("Quick estimates", "Qwen"):
        if method == "Quick estimates":
            context = QuickClient()
        elif qwen is not None:
            # The desktop owns the worker and manages its lifetime.
            context = nullcontext(qwen)
        elif cached_reviews(records, cache, QwenLocalClient) is not None:
            return 0
        else:
            context = create_inference_client(backend="local")
        with context as client:
            pipeline = ScoringPipeline(get_default_config(), cache, client)
            reviews = photo_scores(
                records, pipeline, progress=progress, cancelled=cancelled
            )
            return len(records) - len(reviews)
    if method in ("Apple Vision", "Curator"):
        scores, _ = keeper_ratings(
            records,
            cache,
            assess_curator,
            mode="apple" if method == "Apple Vision" else "curator",
            progress=progress,
            cancelled=cancelled,
        )
        return len(records) - len(scores)
    raise ValueError("Choose an offline ranking.")


class ComparisonRow(BaseModel):
    method: str
    hits_at_10: int
    hits_at_20: int
    hits_at_30: int
    min_review_for_90: int


class CombinedShortlists(BaseModel):
    """Cost and coverage of looking through every distinct 30% suggestion."""

    reviewed: int
    hits: int
    missed_ids: list[str]


class ComparisonDetails(NamedTuple):
    rows: list[ComparisonRow]
    positions: dict[str, dict[str, int]]
    combined_at_30: CombinedShortlists | None


def cached_reviews(
    records: list[ImageRecord],
    cache: Cache,
    model: type[QuickClient] | type[QwenLocalClient],
    *,
    required: bool = False,
) -> list[ScoringResult] | None:
    """Rebuild the library ratings from a complete, current set of attributes."""
    reducer = ScoringReducer(get_default_config())
    results = []
    for r in records:
        attrs = saved_attributes(
            cache, r.image_id, model.model_name, model.model_version
        )
        if attrs is None:
            if required:
                raise ModelNotAvailableError(
                    "Some saved reviews are missing or incomplete. Set up the model and retry."
                )
            return None
        results.append(reducer.compute_scores(r.image_id, r.relative_path, attrs))
    return results


def _technical_from_both(
    records: list[ImageRecord], cache: Cache
) -> dict[str, float] | None:
    """Rebuild only the shared pixel criterion when neither visual set is complete."""
    reducer = ScoringReducer(get_default_config())
    scores = {}
    for r in records:
        attrs = cache.get_attributes(
            r.image_id, QuickClient.model_name, QuickClient.model_version
        ) or saved_attributes(
            cache, r.image_id, QwenLocalClient.model_name, QwenLocalClient.model_version
        )
        if attrs is None:
            return None
        row = reducer.compute_scores(r.image_id, r.relative_path, attrs)
        scores[r.image_id] = rating(row, "quality")
    return scores


def _saved_visual_scores(
    scenes: dict[str, apple.Scene], cache: Cache
) -> Iterator[tuple[str, dict[str, float]]]:
    """Each successive edit requires all the features of the previous one."""
    features = {}
    for mode, argument, model in (
        ("apple-siglip", "assessments", siglip),
        ("apple-siglip-qwen", "qwen", qwen_vision),
        ("apple-scenes", "scene_features", scene_models),
    ):
        rows = {}
        for key in scenes:
            row = saved_prediction(key, cache, (model.MODEL, model.REVISION))
            if not isinstance(row, model.Assessment):
                return
            rows[key] = row
        features[argument] = rows
        yield RANKERS[mode], siglip_priorities(scenes=scenes, **features)
    if joint_opening.pool_size(len(scenes)) and all(
        opening_reviews.saved(cache, key) is not None for key in scenes
    ):
        yield (
            RANKERS["apple-five"],
            siglip_priorities(
                scenes=scenes, opening=opening_reviews.opening(cache), **features
            ),
        )


def saved_scores(
    records: list[ImageRecord], cache: Cache
) -> Iterator[tuple[str, dict[str, float]]]:
    """Never use reference labels or partial caches to construct an order."""
    methods = {
        RANKERS["apple"]: (apple.MODEL, apple.revision()),
        RANKERS["curator"]: (curator.MODEL, curator.REVISION),
    }
    complete = {}
    assessments = {}
    for name, key in methods.items():
        scores = {}
        for record in records:
            value = saved_prediction(record.image_id, cache, key)
            if value is None:
                break
            scores[record.image_id] = 100 * value.score
            if isinstance(value, curator.Assessment):
                assessments[record.image_id] = value
        else:
            complete[name] = scores
            yield name, scores
    if len(complete) == 2:
        yield (
            RANKERS["apple-curator"],
            blend(complete[RANKERS["apple"]], complete[RANKERS["curator"]]),
        )

    if records:
        scenes = {}
        for record in records:
            scene = saved_scene(record.image_id, cache)
            if scene is None:
                break
            scenes[record.image_id] = scene
        else:
            if vision := complete.get(RANKERS["apple"]):
                yield RANKERS["apple-highlights"], highlight_priorities(vision, scenes)
            if assessments and assessments.keys() == scenes.keys():
                try:
                    priorities = editor_priorities(assessments, scenes)
                except ValueError:
                    # An invalid cached vector still permits the scalar Curator row.
                    pass
                else:
                    yield RANKERS["apple-editor"], priorities
            yield from _saved_visual_scores(scenes, cache)

    technical = None
    for mode, client in (("quick", QuickClient), ("local", QwenLocalClient)):
        reviews = cached_reviews(records, cache, client)
        if reviews is None:
            continue
        for criterion in ("standout", "portfolio"):
            yield (
                ranking_name(mode, criterion),
                {r.image_id: rating(r, criterion) for r in reviews},
            )
        if technical is None:
            technical = {r.image_id: rating(r, "quality") for r in reviews}
    if technical is None:
        technical = _technical_from_both(records, cache)
    if technical is not None:
        yield ranking_name("quick", "quality"), technical


def compare_saved(
    records: list[ImageRecord],
    keeper_ids: list[str],
    cache: Cache,
    *,
    group_similar: bool = False,
) -> list[ComparisonRow]:
    """Keep local photo identifiers out of the comparison endpoint and exports."""
    return comparison_details(
        records, keeper_ids, cache, group_similar=group_similar
    ).rows


def comparison_details(
    records: list[ImageRecord],
    keeper_ids: list[str],
    cache: Cache,
    *,
    group_similar: bool = False,
    primary_order: tuple[str, list[str]] | None = None,
    library_snapshot: bool = False,
) -> ComparisonDetails:
    """Return aggregate rows and each keeper's one-based rank by method."""
    if not keeper_ids:
        raise ValueError("Provide at least one independent keeper.")
    for record in records:
        record.require_current()
    ids = sorted(r.image_id for r in records)
    keepers = set(keeper_ids)
    rows = []
    positions: dict[str, dict[str, int]] = {}
    combined: set[str] = set()
    groups = None
    orders = []
    # Custom weights and previously paid reviews have no standard cached
    # comparison. Reuse the verified, already grouped desktop order verbatim.
    if library_snapshot and primary_order and sorted(primary_order[1]) == ids:
        orders.append(primary_order)
    for name, scores in saved_scores(records, cache):
        if library_snapshot and primary_order and name == primary_order[0]:
            continue
        order = sorted(ids, key=scores.get, reverse=True)
        if group_similar:
            if groups is None:
                groups = visual_groups(records, cache)
            order, _ = prioritize_groups(order, groups)
        if primary_order and name == primary_order[0] and order != primary_order[1]:
            # A concurrent review could have completed a skipped frame since
            # shortlisting. Never present that different order as the primary.
            continue
        orders.append((name, order))
        # A tiny folder uses the scene order directly. Keep the requested
        # primary label in that folder's comparison without duplicating it
        # in every other report or loading an unused model.
        if (
            name == RANKERS["apple-scenes"]
            and not joint_opening.pool_size(len(order))
            and primary_order == (RANKERS["apple-five"], order)
        ):
            orders.append(primary_order)
    for name, order in orders:
        report = evaluate_keepers(ids, keeper_ids, order)
        combined.update(order[: report.budget])
        for key, rank in report.keeper_ranks.items():
            if rank is not None:
                positions.setdefault(key, {})[name] = rank
        rows.append(
            ComparisonRow(
                method=name,
                hits_at_10=len(keepers.intersection(order[: len(ids) // 10])),
                hits_at_20=len(keepers.intersection(order[: len(ids) // 5])),
                hits_at_30=report.hits,
                min_review_for_90=report.min_review_for_90,
            )
        )
    coverage = None
    if len(rows) > 1:
        # This is a diagnostic only. Joining shortlists usually exceeds the
        # budget, and it can still miss a photographer's preferred frame.
        coverage = CombinedShortlists(
            reviewed=len(combined),
            hits=len(keepers & combined),
            missed_ids=sorted(
                keepers - combined, key=lambda k: (min(positions[k].values()), k)
            ),
        )
    return ComparisonDetails(rows, positions, coverage)
