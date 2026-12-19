"""Generate complete display orders from photos alone, without owner decisions."""

from collections.abc import Iterable
from contextlib import nullcontext
from pathlib import Path

from photo_score.config import get_default_config
from photo_score.inference.factory import create_inference_client
from photo_score.inference.local.curator import Curator
from photo_score.inference.local.siglip import Siglip
from photo_score.ingestion.discover import discover_images
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.editor import SiglipWeights
from photo_score.triage.local import CRITERIA, review_ratings
from photo_score.triage.reference import collection_id
from photo_score.triage.selection import KEEPER_MODES, keeper_ratings, rank_photos

from .variety import signature, spread

KEEPER_BACKENDS = (*KEEPER_MODES, "variety")
BACKENDS = ("quick", "local", *KEEPER_BACKENDS)
Rankings = dict[str, list[str]]


def original_siglip() -> SiglipWeights:
    """Keep the original eight-trip test reproducible as the app changes."""
    from . import _siglip_weights as w

    return SiglipWeights(w.RATING, w.POOLED, w.BLOCK_9, w.BLOCK_18, w.VISION)


def expanded_siglip() -> SiglipWeights:
    """Keep the original 0.6.1 comparisons independent of future app changes."""
    from . import _expanded_weights as w

    return SiglipWeights(
        w.RATING,
        w.POOLED,
        w.BLOCK_9,
        w.BLOCK_18,
        w.VISION,
        (w.NEAR_POOLED, w.NEAR_VISION),
    )


def rank_061(
    root: Path, collections: Iterable[tuple[str, list[ImageRecord]]]
) -> Rankings:
    return rank_collections(
        root, collections, "apple-siglip", "keepers", siglip_weights=expanded_siglip()
    )


def rank_060(
    root: Path,
    collections: Iterable[tuple[str, list[ImageRecord]]],
    backend: str,
    criteria: str,
) -> Rankings:
    weights = original_siglip() if backend == "apple-siglip" else None
    return rank_collections(
        root, collections, backend, criteria, siglip_weights=weights
    )


def rank_collections(
    root: Path,
    collections: Iterable[tuple[str, list[ImageRecord]]],
    backend: str,
    criteria: str,
    group_similar: bool = False,
    *,
    siglip_weights: SiglipWeights | None = None,
) -> Rankings:
    if backend not in BACKENDS:
        raise ValueError("This benchmark runs offline.")
    if backend in KEEPER_BACKENDS and criteria != "keepers":
        raise ValueError("This model ranks for keepers.")
    if backend not in KEEPER_BACKENDS and criteria not in CRITERIA:
        raise ValueError("Choose a supported library criterion.")
    if backend == "variety" and group_similar:
        raise ValueError("Evaluate each diversity method separately.")
    rankings = {}
    cache = Cache(root / "eval.db")
    curator = Curator() if backend in KEEPER_BACKENDS else None
    siglip = Siglip() if backend == "apple-siglip" else None
    with (
        nullcontext() if curator else create_inference_client(backend=backend)
    ) as client:
        pipeline = ScoringPipeline(get_default_config(), cache, client)
        for album, photos in collections:
            if curator:
                mode = "apple-curator" if backend == "variety" else backend
                ratings, _ = keeper_ratings(
                    photos,
                    cache,
                    curator.assess,
                    mode=mode,
                    assess_siglip=siglip.assess if siglip else None,
                    siglip_weights=siglip_weights,
                )
                if backend == "variety":
                    keys = {k: signature(cache, k) for k in ratings}
                    rankings[album] = spread(ratings, keys)
                    continue
            else:
                ratings = review_ratings(photos, pipeline, criteria)
            result = rank_photos(photos, ratings, cache, group_similar=group_similar)
            rankings[album] = [r.image_id for r in result.ordered]
    return rankings


def opaque_photos(root: Path, collection: str, count: int) -> list[ImageRecord]:
    """Verify contents, discovery order and the absence of source filenames."""
    photos = discover_images(root / "opaque", strict=True)
    if (
        len(photos) != count
        or collection_id(photos) != collection
        or any(
            p.relative_path not in (p.image_id + ".jpg", p.image_id + ".png")
            for p in photos
        )
    ):
        raise ValueError(f"Prepare the exact {count} unmarked photos before ranking.")
    return photos


def rank_opaque(
    root: Path,
    collection: str,
    count: int,
    backend: str,
    criterion: str,
    grouped: bool,
) -> tuple[list[str], list[str]]:
    """Rank one verified collection before reading any scene labels or picks."""
    photos = opaque_photos(root, collection, count)
    order = rank_collections(root, [("frames", photos)], backend, criterion, grouped)[
        "frames"
    ]
    missing = sorted({p.image_id for p in photos} - set(order))
    return order, missing
