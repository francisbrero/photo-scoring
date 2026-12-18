"""Photos router for fetching and serving scored photos."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from datetime import datetime

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, ValidationError

from ..dependencies import CurrentUser, SupabaseClient, require_internal_key
from ..services.library import (
    IMAGE_EXTENSIONS,
    MAX_FILE_SIZE,
    ScoreResponse,
    UploadResponse,
    download_photo,
    photo_urls,
    save_library_photo,
    scene_columns,
    score_library_photo,
)
from ..services.openrouter import InferenceError, OpenRouterService
from ..services.reviews import decode_preview, review_image
from ..services.scoring import Attributes, ScoringWeights, compute_scores
from .photo_serve import redirect_photo, serve_photo

router = APIRouter()


class PhotoResponse(BaseModel):
    """Scored photo information."""

    id: str
    image_path: str  # Storage path relative to user folder
    original_filename: str | None  # Original filename when uploaded
    image_url: str | None  # Signed URL for displaying the image
    final_score: float | None
    aesthetic_score: float | None
    technical_score: float | None
    # Individual attribute scores (0-1 scale)
    composition: float | None
    subject_strength: float | None
    visual_appeal: float | None
    sharpness: float | None
    exposure_balance: float | None
    noise_level: float | None
    # Metadata
    description: str | None
    explanation: str | None
    improvements: str | None
    scene_type: str | None
    lighting: str | None
    subject_position: str | None
    location_name: str | None
    location_country: str | None
    features_json: str | None  # JSON string for frontend compatibility
    # Legacy model-specific scores (deprecated)
    qwen_aesthetic: float | None
    gpt4o_aesthetic: float | None
    gemini_aesthetic: float | None
    created_at: datetime


class PhotosListResponse(BaseModel):
    """Paginated list of photos."""

    photos: list[PhotoResponse]
    total: int
    limit: int
    offset: int
    has_more: bool


def _json_object(value: object) -> dict:
    """Some older rows stored their JSON as text."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _photo_response(row: dict, image_url: str | None) -> PhotoResponse:
    model_scores = _json_object(row.get("model_scores"))
    features = _json_object(row.get("features_json"))
    scene = scene_columns(features)
    return PhotoResponse(
        id=row["id"],
        image_path=row["storage_path"],
        original_filename=row.get("original_filename"),
        image_url=image_url,
        final_score=row.get("final_score"),
        aesthetic_score=row.get("aesthetic_score"),
        technical_score=row.get("technical_score"),
        # Individual attribute scores from model_scores JSONB
        composition=model_scores.get("composition"),
        subject_strength=model_scores.get("subject_strength"),
        visual_appeal=model_scores.get("visual_appeal"),
        sharpness=model_scores.get("sharpness"),
        exposure_balance=model_scores.get("exposure_balance"),
        noise_level=model_scores.get("noise_level"),
        description=row.get("description"),
        explanation=row.get("explanation"),
        improvements=row.get("improvements"),
        scene_type=row.get("scene_type") or scene["scene_type"],
        lighting=row.get("lighting") or scene["lighting"],
        subject_position=row.get("subject_position") or scene["subject_position"],
        location_name=row.get("location_name"),
        location_country=row.get("location_country"),
        features_json=json.dumps(features) if features else None,
        qwen_aesthetic=model_scores.get("qwen_aesthetic"),
        gpt4o_aesthetic=model_scores.get("gpt4o_aesthetic"),
        gemini_aesthetic=model_scores.get("gemini_aesthetic"),
        created_at=row["created_at"],
    )


@router.get("", response_model=PhotosListResponse)
def list_photos(
    user: CurrentUser,
    supabase: SupabaseClient,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    sort_by: str = Query(
        default="created_at", pattern="^(created_at|final_score|aesthetic_score|technical_score)$"
    ),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
):
    """Get scored photos for the authenticated user.

    Returns paginated list sorted by the specified field.
    """
    # Build query
    query = supabase.table("scored_photos").select("*", count="exact").eq("user_id", user.id)

    # Apply sorting
    if sort_order == "desc":
        query = query.order(sort_by, desc=True)
    else:
        query = query.order(sort_by)

    # Apply pagination
    query = query.order("id").range(offset, offset + limit - 1)

    result = query.execute()

    # Get total count
    total = result.count if result.count is not None else len(result.data)

    urls = photo_urls(supabase, result.data)
    photos = [_photo_response(row, urls.get(row["storage_path"])) for row in result.data]

    return PhotosListResponse(
        photos=photos,
        total=total,
        limit=limit,
        offset=offset,
        has_more=offset + len(photos) < total,
    )


@router.get("/{photo_id}", response_model=PhotoResponse)
def get_photo(
    photo_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Get a single photo by ID."""
    result = (
        supabase.table("scored_photos")
        .select("*")
        .eq("id", photo_id)
        .eq("user_id", user.id)
        .execute()
    )

    if not result.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Photo not found",
        )

    row = result.data[0]
    urls = photo_urls(supabase, [row])
    return _photo_response(row, urls.get(row["storage_path"]))


@router.delete("/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_photo(
    photo_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Keep the library record available for a retry if storage fails."""
    photo = await _owned_photo(supabase, photo_id, user.id)
    active = (
        supabase.table("scoring_queue")
        .select("id")
        .eq("photo_id", photo_id)
        .eq("user_id", user.id)
        .in_("status", ["pending", "processing"])
    )
    if (await asyncio.to_thread(active.execute)).data:
        raise HTTPException(
            409, "Wait for the current review to finish before deleting this photo."
        )
    try:
        bucket = supabase.storage.from_("photos")
        await asyncio.to_thread(bucket.remove, [photo["storage_path"]])
    except Exception as exc:
        raise HTTPException(502, "Could not remove the photo from storage. Please retry.") from exc

    delete = supabase.table("scored_photos").delete().eq("id", photo_id).eq("user_id", user.id)
    await asyncio.to_thread(delete.execute)


@router.get("/{photo_id}/image")
async def get_photo_image(
    photo_id: str, user: CurrentUser, supabase: SupabaseClient
) -> RedirectResponse:
    """Get a signed URL for one owned photo."""
    photo = await _owned_photo(supabase, photo_id, user.id)
    return await redirect_photo(supabase, photo["storage_path"])


# Both older image URLs share one ownership check and signing implementation.
router.add_api_route("/serve/{path:path}", serve_photo, methods=["GET"])


class QueuedScoreResponse(BaseModel):
    """Response when a photo is queued for scoring."""

    id: str
    queue_id: str
    status: str  # "queued"
    position: int | None  # Queue position (optional)
    message: str
    credits_remaining: int


class QueueStatusResponse(BaseModel):
    """Response for queue status check."""

    photo_id: str
    status: str  # "pending", "processing", "completed", "failed"
    position: int | None  # Queue position if pending
    error_message: str | None  # Error message if failed
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class ScoreDirectRequest(BaseModel):
    """Request to score an image without storing it."""

    image_data: str  # Base64-encoded image
    image_hash: str | None = None  # Optional, computed if not provided


class ScoreDirectResponse(BaseModel):
    """Full scoring response without storage."""

    image_hash: str
    final_score: float
    aesthetic_score: float
    technical_score: float
    # Individual attributes
    composition: float
    subject_strength: float
    visual_appeal: float
    sharpness: float
    exposure_balance: float
    noise_level: float
    # Critique and metadata
    explanation: str
    improvements: list[str]
    description: str
    # Credits
    credits_remaining: int
    cached: bool


class RescoreRequest(BaseModel):
    """Request body for rescoring photos."""

    photo_ids: list[str] | None = Field(
        None, description="List of photo IDs to rescore. If None, rescore all photos."
    )
    weights: ScoringWeights = Field(
        default_factory=ScoringWeights,
        description="Custom scoring weights. Uses defaults if not provided.",
    )
    persist: bool = Field(
        default=False,
        description="If true, update stored scores in database.",
    )


class RescoredPhoto(Attributes):
    id: str
    final_score: float
    aesthetic_score: float
    technical_score: float


class RescoreResponse(BaseModel):
    """Response from rescoring operation."""

    photos: list[RescoredPhoto]
    total_rescored: int
    skipped: int
    persisted: bool


@router.post("/upload", response_model=UploadResponse)
async def upload_photo(
    user: CurrentUser,
    supabase: SupabaseClient,
    file: UploadFile = File(...),
):
    """Upload a photo for scoring.

    The photo is stored in Supabase Storage and a record is created
    in the scored_photos table. Scoring is done separately via the
    /photos/{id}/score endpoint.

    HEIC/HEIF files are automatically converted to JPEG for browser compatibility.

    If the same image (by content hash) has already been uploaded by this user,
    returns the existing photo instead of creating a duplicate.
    """
    if file.content_type not in IMAGE_EXTENSIONS:
        raise HTTPException(400, "File type not supported. Use JPEG, PNG, WebP or HEIF.")
    response, _ = await asyncio.to_thread(
        save_library_photo,
        supabase,
        user.id,
        await file.read(MAX_FILE_SIZE + 1),
        file.filename or "photo.jpg",
    )
    return response


@router.post("/score-direct", response_model=ScoreDirectResponse)
async def score_direct(
    request: ScoreDirectRequest,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Review a preview without storing the image. Share the account's cached scores."""
    result = await review_image(
        supabase, user.id, decode_preview(request.image_data), request.image_hash
    )
    return ScoreDirectResponse(
        image_hash=result.image_hash,
        **result.scores,
        **Attributes.model_validate(result.attributes).model_dump(),
        explanation=result.critique.get("explanation", ""),
        improvements=result.critique.get("improvements", []),
        description=result.metadata["description"],
        credits_remaining=result.balance,
        cached=result.cached,
    )


@router.post("/{photo_id}/score/queue", response_model=QueuedScoreResponse)
async def queue_photo_scoring(
    photo_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
    background_tasks: BackgroundTasks,
):
    """Reserve one credit for a queued review. Refund on a cache hit or failure."""
    result = await asyncio.to_thread(
        supabase.rpc("enqueue_photo", {"p_user_id": user.id, "p_photo_id": photo_id}).execute
    )
    job = result.data
    if job["state"] == "missing":
        raise HTTPException(404, "Photo not found")
    if job["state"] == "scored":
        raise HTTPException(400, "Photo has already been scored")
    if job["state"] == "busy":
        raise HTTPException(400, "Photo is already queued for scoring")
    if job["state"] == "insufficient":
        raise HTTPException(402, "Insufficient credits to queue this photo.")

    # The API and an optional Edge worker can race safely to claim one job.
    background_tasks.add_task(process_queued_photo, supabase, user.id, photo_id, job["id"])
    return QueuedScoreResponse(
        id=photo_id,
        queue_id=job["id"],
        status="queued",
        position=None,
        message="Photo queued for scoring. Poll /status for updates.",
        credits_remaining=job["balance"],
    )


@router.get("/{photo_id}/status", response_model=QueueStatusResponse)
async def get_scoring_status(
    photo_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Show direct scores too, even if an earlier queue attempt failed."""
    photo = await _owned_photo(supabase, photo_id, user.id)
    query = (
        supabase.table("scoring_queue").select("*").eq("photo_id", photo_id).eq("user_id", user.id)
    )
    rows = (await asyncio.to_thread(query.execute)).data
    job = rows[0] if rows else {}
    if photo.get("final_score") is not None:
        return QueueStatusResponse(
            photo_id=photo_id,
            status="completed",
            position=None,
            error_message=None,
            created_at=job.get("created_at") or photo["created_at"],
            started_at=job.get("started_at"),
            completed_at=photo.get("updated_at") or job.get("completed_at"),
        )
    if not job:
        raise HTTPException(404, "Photo is not in the scoring queue")
    position = None
    if job["status"] == "pending":
        previous = (
            supabase.table("scoring_queue")
            .select("id", count="exact", head=True)
            .eq("status", "pending")
            .lt("created_at", job["created_at"])
        )
        position = ((await asyncio.to_thread(previous.execute)).count or 0) + 1
    return QueueStatusResponse(**job, position=position)


@router.post("/{photo_id}/score", response_model=ScoreResponse)
async def score_photo(
    photo_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Review an uploaded photo. A new review costs one credit, cache hits are free."""
    photo = await _owned_photo(supabase, photo_id, user.id)
    if photo.get("final_score") is not None:
        raise HTTPException(400, "Photo has already been scored")

    image = await download_photo(supabase, photo["storage_path"])
    return await score_library_photo(supabase, user.id, photo_id, image)


async def _owned_photo(supabase: SupabaseClient, photo_id: str, user_id: str) -> dict:
    query = supabase.table("scored_photos").select("*").eq("id", photo_id).eq("user_id", user_id)
    rows = (await asyncio.to_thread(query.execute)).data
    if not rows:
        raise HTTPException(404, "Photo not found")
    return rows[0]


async def _library_rows(
    supabase: SupabaseClient,
    user_id: str,
    columns: str,
    required: str,
    ids: list[str] | None = None,
) -> AsyncIterator[dict]:
    """Page through every matching row, including collections over 1,000 photos."""
    wanted = None if ids is None else set(ids)
    if wanted is not None and not wanted:
        return
    offset = 0
    while True:
        query = (
            supabase.table("scored_photos")
            .select(columns)
            .eq("user_id", user_id)
            .not_.is_(required, "null")
            .order("id")
        )
        # A long list of UUIDs can exceed the server's URL limit.
        if wanted is not None and len(wanted) <= 100:
            query = query.in_("id", list(wanted))
        page = query.range(offset, offset + 499)
        rows = (await asyncio.to_thread(page.execute)).data or []
        for row in rows:
            if wanted is None or row["id"] in wanted:
                yield row
        if len(rows) < 500:
            break
        offset += len(rows)


@router.post("/rescore", response_model=RescoreResponse)
async def rescore_photos(
    request: RescoreRequest,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Recompute scores from six saved attributes. Never call a model or charge."""
    rescored: list[RescoredPhoto] = []
    skipped = 0
    async for photo in _library_rows(
        supabase, user.id, "id, model_scores", "model_scores", request.photo_ids
    ):
        try:
            attributes = Attributes.model_validate(_json_object(photo["model_scores"]))
        except ValidationError:
            # Historical aggregate scores cannot be turned into six measurements.
            skipped += 1
            continue
        scores = compute_scores(attributes, request.weights)
        if request.persist:
            update = (
                supabase.table("scored_photos")
                .update(scores)
                .eq("id", photo["id"])
                .eq("user_id", user.id)
            )
            if not (await asyncio.to_thread(update.execute)).data:
                skipped += 1
                continue
        rescored.append(RescoredPhoto(id=photo["id"], **scores, **attributes.model_dump()))
    return RescoreResponse(
        photos=rescored,
        total_rescored=len(rescored),
        skipped=skipped,
        persisted=request.persist and bool(rescored),
    )


async def _refresh_feedback(supabase: SupabaseClient, user_id: str, photo: dict) -> None:
    image = await download_photo(supabase, photo["storage_path"])
    service = OpenRouterService()
    try:
        review = await service.review(image)
    except InferenceError as exc:
        raise HTTPException(503 if exc.retryable else 500, exc.message) from exc
    critique = review.critique.model_dump()
    update = (
        supabase.table("scored_photos")
        .update(
            {
                "explanation": service.format_explanation(critique),
                "improvements": service.format_improvements(critique),
                "features_json": photo.get("features_json") or review.features,
            }
        )
        .eq("id", photo["id"])
        .eq("user_id", user_id)
    )
    if not (await asyncio.to_thread(update.execute)).data:
        raise HTTPException(404, "Photo no longer exists")


@router.post("/{photo_id}/regenerate")
async def regenerate_explanation(
    photo_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Refresh feedback on request, or score an unreviewed image first."""
    photo = await _owned_photo(supabase, photo_id, user.id)
    if photo.get("final_score") is None:
        scored = await score_photo(photo_id, user, supabase)
        return {
            "message": "Photo scored successfully",
            "id": photo_id,
            "scored": True,
            "final_score": scored.final_score,
        }

    await _refresh_feedback(supabase, user.id, photo)
    return {
        "message": "Critique regenerated successfully",
        "id": photo_id,
        "scored": False,
    }


@router.post("/regenerate-all")
async def regenerate_all_explanations(
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Explicitly request fresh feedback for each scored photo, keeping the scores."""
    updated = failed = 0
    async for photo in _library_rows(
        supabase, user.id, "id, storage_path, features_json", "final_score"
    ):
        try:
            await _refresh_feedback(supabase, user.id, photo)
            updated += 1
        except HTTPException as exc:
            if exc.status_code in (500, 503):
                raise
            failed += 1
    return {"message": f"Regenerated {updated} photos", "updated": updated, "failed": failed}


class ProcessQueueRequest(BaseModel):
    """Request body for processing queue jobs."""

    photo_id: str
    user_id: str
    queue_id: str | None = None


class ProcessQueueResponse(BaseModel):
    """Response from queue processing."""

    success: bool
    photo_id: str
    final_score: float | None = None
    error: str | None = None


@router.post(
    "/internal/process-queue",
    response_model=ProcessQueueResponse,
    dependencies=[Depends(require_internal_key)],
)
async def internal_process_queue(
    request: ProcessQueueRequest,
    supabase: SupabaseClient,
):
    """Process a photo previously submitted through the queue endpoint."""
    return await process_queued_photo(supabase, request.user_id, request.photo_id, request.queue_id)


async def process_queued_photo(
    supabase: SupabaseClient, user_id: str, photo_id: str, queue_id: str | None
) -> ProcessQueueResponse:
    """Claim a pending job exactly once, including when a webhook is retried."""
    claim = (
        supabase.table("scoring_queue")
        .update({"status": "processing", "started_at": "now()"})
        .eq("user_id", user_id)
        .eq("photo_id", photo_id)
        .eq("status", "pending")
    )
    if queue_id is not None:
        claim = claim.eq("id", queue_id)
    jobs = (await asyncio.to_thread(claim.execute)).data
    if not jobs:
        return ProcessQueueResponse(success=False, photo_id=photo_id, error="No pending job")

    cached = False
    error = None
    score = None
    try:
        photo = await _owned_photo(supabase, photo_id, user_id)
        if photo.get("final_score") is not None:
            score, cached = photo["final_score"], True
        else:
            image = await download_photo(supabase, photo["storage_path"])
            result = await score_library_photo(supabase, user_id, photo_id, image, prepaid=True)
            score, cached = result.final_score, result.cached
    except HTTPException as exc:
        error = str(exc.detail)
    except Exception:
        logging.getLogger(__name__).exception("Queued photo review failed")
        error = "Could not save this review. Please try again."
    finish = supabase.rpc(
        "finish_queued_photo",
        {"p_job_id": jobs[0]["id"], "p_error": error, "p_cached": cached},
    )
    await asyncio.to_thread(finish.execute)
    return ProcessQueueResponse(
        success=error is None, photo_id=photo_id, final_score=score, error=error
    )
