"""Inference router for AI-powered photo analysis."""

import time
from collections import defaultdict

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from ..dependencies import CurrentUser, SupabaseClient
from ..services.reviews import decode_preview, review_image

router = APIRouter()

# Simple in-memory rate limiter (per user)
# In production, use Redis or similar
_rate_limits: dict[str, list[float]] = defaultdict(list)
RATE_LIMIT_REQUESTS = 10  # requests per window
RATE_LIMIT_WINDOW = 60  # seconds


def check_rate_limit(user_id: str) -> bool:
    """Check if user is within rate limits. Returns True if allowed."""
    now = time.time()
    window_start = now - RATE_LIMIT_WINDOW

    # Clean old entries
    _rate_limits[user_id] = [t for t in _rate_limits[user_id] if t > window_start]

    if len(_rate_limits[user_id]) >= RATE_LIMIT_REQUESTS:
        return False

    _rate_limits[user_id].append(now)
    return True


class AnalyzeRequest(BaseModel):
    """Request body for image analysis."""

    image_data: str = Field(..., description="Base64-encoded image data")
    image_hash: str | None = Field(
        None, description="SHA256 hash of image (computed if not provided)"
    )


class AttributesResponse(BaseModel):
    """Normalized image attributes from AI analysis."""

    image_id: str
    composition: float = Field(..., ge=0, le=1)
    subject_strength: float = Field(..., ge=0, le=1)
    visual_appeal: float = Field(..., ge=0, le=1)
    sharpness: float = Field(..., ge=0, le=1)
    exposure_balance: float = Field(..., ge=0, le=1)
    noise_level: float = Field(..., ge=0, le=1)
    model_name: str
    model_version: str


class ScoresResponse(BaseModel):
    """Computed scores from attributes."""

    aesthetic_score: float
    technical_score: float
    final_score: float


class CritiqueResponse(BaseModel):
    """Critique and recommendations from AI analysis."""

    explanation: str = ""
    improvements: list[str] = []
    description: str = ""


class AnalyzeResponse(BaseModel):
    """Response from image analysis."""

    attributes: AttributesResponse
    scores: ScoresResponse
    critique: CritiqueResponse | None = None
    credits_remaining: int
    cached: bool = Field(
        False, description="Whether result was retrieved from cache (no credit charged)"
    )


class MetadataRequest(BaseModel):
    """Request body for metadata extraction."""

    image_data: str = Field(..., description="Base64-encoded image data")
    image_hash: str | None = Field(None, description="SHA256 hash of image")


class MetadataResponse(BaseModel):
    """Image metadata from AI analysis."""

    description: str
    location_name: str | None
    location_country: str | None
    credits_remaining: int
    cached: bool = False


def _check_limit(user_id: str) -> None:
    if not check_rate_limit(user_id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded. Maximum {RATE_LIMIT_REQUESTS} requests per minute.",
        )


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_image(
    request: AnalyzeRequest,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Review a preview using one credit per new image. Cache hits are free."""
    _check_limit(user.id)
    result = await review_image(
        supabase, user.id, decode_preview(request.image_data), request.image_hash
    )
    return AnalyzeResponse(
        attributes=AttributesResponse.model_validate(
            {
                "image_id": result.image_hash,
                "model_name": "legacy",
                "model_version": "legacy",
                **result.attributes,
            }
        ),
        scores=ScoresResponse(**result.scores),
        critique=CritiqueResponse(**result.critique) if result.critique else None,
        credits_remaining=result.balance,
        cached=result.cached,
    )


@router.post("/metadata", response_model=MetadataResponse)
async def extract_metadata(
    request: MetadataRequest,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Read metadata from the same review. A new review costs one credit."""
    _check_limit(user.id)
    result = await review_image(
        supabase,
        user.id,
        decode_preview(request.image_data),
        request.image_hash,
        metadata_only=True,
    )
    return MetadataResponse(
        description=result.metadata["description"],
        location_name=result.metadata.get("location_name"),
        location_country=result.metadata.get("location_country"),
        credits_remaining=result.balance,
        cached=result.cached,
    )
