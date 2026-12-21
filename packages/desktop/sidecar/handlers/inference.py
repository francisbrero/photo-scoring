"""Offline screening and opt-in cloud review."""

import asyncio
import os
import sys
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from PIL import Image
from pydantic import BaseModel, Field

from photo_score.config.loader import load_config
from photo_score.inference.client import OpenRouterClient, OpenRouterError
from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.quick import QuickClient
from photo_score.ingestion.discover import compute_image_id, image_record
from photo_score.models import CLI_REVISION, CLOUD_REVISION, DEFAULT_VISION_MODEL
from photo_score.scoring.explanations import ExplanationGenerator
from photo_score.scoring.pipeline import ScoringPipeline, saved_attributes, saved_review
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord, NormalizedAttributes

from .auth import get_auth_token
from .cloud_client import (
    AuthenticationError,
    CloudInferenceError,
    InsufficientCreditsError,
)
from .cloud_client import (
    score_image as cloud_score_image,
)
from .local_ai import local_ai

# Get root path for config files - handle PyInstaller bundle
if getattr(sys, "frozen", False):
    # Running as compiled executable
    ROOT_PATH = Path(sys._MEIPASS)
else:
    # Running in development
    ROOT_PATH = Path(__file__).parent.parent.parent.parent.parent
DEFAULT_CONFIG = ROOT_PATH / "configs" / "default.yaml"

router = APIRouter()

# Desktop cloud model identity — filter cache lookups to these values
# to prevent local CLI scores or CLI cloud scores from leaking in.
CLOUD_MODEL_NAME = DEFAULT_VISION_MODEL
CLOUD_MODEL_VERSION = CLOUD_REVISION


class ScoreRequest(BaseModel):
    """Request to score an image."""

    image_path: str
    config_path: str | None = None
    # Older clients only provide a path. Check the discovery hash when available.
    image_id: str | None = None


class AttributesResponse(BaseModel):
    """Normalized attributes for an image."""

    image_id: str
    composition: float
    subject_strength: float
    visual_appeal: float
    sharpness: float
    exposure_balance: float
    noise_level: float
    model_name: str | None = None
    model_version: str | None = None


class ScoreResponse(BaseModel):
    """Scoring result for an image."""

    image_id: str
    image_path: str
    final_score: float
    aesthetic_score: float
    technical_score: float
    attributes: AttributesResponse
    explanation: str
    improvements: list[str] = []
    description: str = ""
    cached: bool
    credits_remaining: int | None = None


Backend = Literal["quick", "local", "openrouter", "cloud"]


@lru_cache(maxsize=1)
def _defaults():
    # Avoid reading and validating the same YAML for every thumbnail.
    return load_config(DEFAULT_CONFIG)


def cached_attributes(
    cache: Cache, image_id: str, backend: Backend
) -> NormalizedAttributes | None:
    if backend == "quick":
        return cache.get_attributes(
            image_id, QuickClient.model_name, QuickClient.model_version
        )
    if backend == "local":
        return saved_attributes(
            cache, image_id, local_ai.model_name, local_ai.model_version
        )
    if backend == "openrouter":
        try:
            return saved_attributes(cache, image_id, DEFAULT_VISION_MODEL, CLI_REVISION)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    current = cache.get_attributes(image_id, CLOUD_MODEL_NAME, CLOUD_MODEL_VERSION)
    # A previous paid desktop review remains available under its original identity.
    return current or cache.get_attributes(
        image_id, "anthropic/claude-3.5-sonnet", "cloud-v1"
    )


def _critique_key(attrs: NormalizedAttributes) -> str:
    if attrs.model_version == "cloud-v1":
        return attrs.image_id
    return f"{attrs.image_id}:{attrs.model_name}:{attrs.model_version}"


def _result(
    path: Path,
    attrs: NormalizedAttributes,
    cache: Cache,
    request: ScoreRequest | None = None,
    cached: bool = True,
    credits: int | None = None,
) -> ScoreResponse:
    config_path = request.config_path if request else None
    config = load_config(Path(config_path)) if config_path else _defaults()
    score = ScoringReducer(config).compute_scores(attrs.image_id, str(path), attrs)
    local = attrs.model_name == QuickClient.model_name
    critique = {}
    if attrs.model_version in (CLI_REVISION, local_ai.model_version):
        stored = saved_review(
            cache, attrs.image_id, attrs.model_name, attrs.model_version
        )
        if stored:
            critique = {
                "description": stored.description,
                "explanation": stored.critique,
                "improvements": [stored.tip],
            }
    elif not local:
        critique = cache.get_critique(_critique_key(attrs)) or {}
    explanation = critique.get("explanation") or ExplanationGenerator(config).generate(
        attrs, score.contributions, score.final_score
    )
    result = ScoreResponse(
        image_id=attrs.image_id,
        image_path=str(path),
        final_score=score.final_score,
        aesthetic_score=score.aesthetic_score,
        technical_score=score.technical_score,
        attributes=AttributesResponse.model_validate(attrs.model_dump()),
        explanation=explanation,
        improvements=critique.get("improvements", []),
        description="Local pixel estimate"
        if local
        else critique.get("description", ""),
        cached=cached,
        credits_remaining=credits,
    )
    if request is not None:
        # A later library score may be the only photo reused in a new test.
        # Cached batches have no individual request and record their scores once.
        cache.record_scores([attrs.image_id])
    return result


def _image_id(path: Path) -> str:
    if not path.is_file():
        raise HTTPException(404, "Image not found")
    return compute_image_id(path)


def _original(path: Path, expected_id: str | None) -> ImageRecord:
    if not path.is_file():
        raise HTTPException(404, "Image not found")
    record = image_record(path, path.name)
    if expected_id is not None and record.image_id != expected_id:
        raise HTTPException(409, "The photo changed. Refresh your folder.")
    return record


@router.get("/attributes", response_model=AttributesResponse | None)
def get_attributes(path: str = Query(...), backend: Backend = "cloud"):
    cache = Cache()
    attrs = cached_attributes(cache, _image_id(Path(path)), backend)
    if not attrs:
        return None
    result = AttributesResponse.model_validate(attrs.model_dump())
    cache.record_scores([attrs.image_id])
    return result


@router.post("/quick-score", response_model=ScoreResponse)
def quick_score(request: ScoreRequest):
    """Dedicated route so an older sidecar cannot silently upload a local request."""
    path = Path(request.image_path)
    image = _original(path, request.image_id)
    image_id = image.image_id
    cache = Cache()
    attrs = cached_attributes(cache, image_id, "quick")
    cached = attrs is not None
    if attrs is None:
        try:
            attrs = QuickClient().analyze_image(
                image_id, path, QuickClient.model_version
            )
        except (ValueError, OSError, Image.DecompressionBombError) as exc:
            raise HTTPException(422, "Unable to read this photo") from exc
        attrs.scored_at = datetime.now(UTC)
        image.require_current()
        cache.store_attributes(attrs)
    return _result(path, attrs, cache, request, cached)


@router.post("/local-score", response_model=ScoreResponse)
def local_score(request: ScoreRequest):
    """Local AI never falls back to a hosted review, even with credentials saved."""
    path = Path(request.image_path)
    image = _original(path, request.image_id)
    cache = Cache()
    pipeline = ScoringPipeline(_defaults(), cache, local_ai)
    try:
        review = pipeline.process(image)
    except ModelNotAvailableError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (InvalidReview, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Unable to read or review this photo.") from exc
    except LocalInferenceError as exc:
        raise HTTPException(503, str(exc)) from exc
    if review is None:
        raise HTTPException(503, "No review returned by Local AI.")
    return _result(path, review.attributes, cache, request, bool(pipeline.hits))


@router.post("/openrouter-score", response_model=ScoreResponse)
def openrouter_score(request: ScoreRequest):
    """Use the same review and cache as the CLI, without a hosted account."""
    path = Path(request.image_path)
    image = _original(path, request.image_id)
    image_id = image.image_id
    cache = Cache()
    attrs = cached_attributes(cache, image_id, "openrouter")
    if attrs:
        return _result(path, attrs, cache, request)
    if not os.getenv("OPENROUTER_API_KEY"):
        raise HTTPException(401, "Add your OpenRouter key in Settings.")
    try:
        with OpenRouterClient() as client:
            pipeline = ScoringPipeline(_defaults(), cache, client)
            review = pipeline.process(image)
    except OpenRouterError as exc:
        raise HTTPException(502, str(exc)) from exc
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Unable to process this photo") from exc
    if review is None:
        raise HTTPException(502, "No review returned")
    return _result(path, review.attributes, cache, request, cached=bool(pipeline.hits))


@router.post("/score", response_model=ScoreResponse)
async def score_image(request: ScoreRequest):
    path = Path(request.image_path)
    image = await asyncio.to_thread(_original, path, request.image_id)
    image_id = image.image_id
    cache = Cache()
    attrs = cached_attributes(cache, image_id, "cloud")
    if attrs:
        return _result(path, attrs, cache, request)
    if not get_auth_token():
        raise HTTPException(401, "Log in for cloud review or choose local scoring.")
    try:
        result = await cloud_score_image(str(path), image_id)
    except AuthenticationError as exc:
        raise HTTPException(401, exc.message) from exc
    except InsufficientCreditsError as exc:
        raise HTTPException(402, exc.message) from exc
    except CloudInferenceError as exc:
        raise HTTPException(exc.status_code, exc.message) from exc
    image.require_current()
    cloud = result.get("attributes", result)
    attrs = NormalizedAttributes.model_validate(
        {
            "model_name": CLOUD_MODEL_NAME,
            "model_version": CLOUD_MODEL_VERSION,
            **cloud,
            "image_id": image_id,
            "scored_at": datetime.now(UTC),
        }
    )
    cache.store_attributes(attrs)
    if critique := result.get("critique"):
        cache.store_critique(
            _critique_key(attrs),
            description=critique.get("description", ""),
            explanation=critique.get("explanation", ""),
            improvements=critique.get("improvements", []),
        )
    return _result(
        path,
        attrs,
        cache,
        request,
        bool(result.get("cached")),
        result.get("credits_remaining"),
    )


@router.post("/rescore", response_model=ScoreResponse)
def rescore_image(request: ScoreRequest, backend: Backend = "cloud"):
    path = Path(request.image_path)
    cache = Cache()
    attrs = cached_attributes(
        cache, _original(path, request.image_id).image_id, backend
    )
    if not attrs:
        raise HTTPException(404, "No cached attributes found. Run score first.")
    return _result(path, attrs, cache, request)


class CachedScoreRequest(BaseModel):
    image_paths: list[str]
    backend: Backend = "cloud"
    image_ids: dict[str, str] = Field(default_factory=dict)


class CachedScoreResponse(BaseModel):
    scores: dict[str, ScoreResponse | None]


@router.post("/cached-scores", response_model=CachedScoreResponse)
def get_cached_scores(request: CachedScoreRequest):
    cache = Cache()
    scores = {}
    for name in request.image_paths:
        path = Path(name)
        try:
            # Discovery already hashed these originals. Older renderers only send paths.
            image_id = request.image_ids.get(name) or _image_id(path)
            attrs = cached_attributes(cache, image_id, request.backend)
            scores[name] = _result(path, attrs, cache) if attrs else None
        except (HTTPException, OSError):
            scores[name] = None
    cache.record_scores(s.image_id for s in scores.values() if s is not None)
    return CachedScoreResponse(scores=scores)


@router.get("/cache/stats")
def get_cache_stats():
    return Cache().get_stats()
