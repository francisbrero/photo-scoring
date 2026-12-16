"""Triage router for grid-based photo filtering."""

import asyncio
import logging
import re
import tempfile
import uuid
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import PurePosixPath

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from postgrest.exceptions import APIError
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from ..dependencies import CurrentUser, SupabaseClient, require_internal_key
from ..services.credits import CreditService, InsufficientCreditsError
from ..services.library import (
    IMAGE_EXTENSIONS,
    MAX_FILE_SIZE,
    download_photo,
    photo_urls,
    save_library_photo,
    score_library_photo,
)
from ..services.triage import TriageService, calculate_triage_credits

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_PHOTOS = 2000


# --- Response Models ---


class TriageProgress(BaseModel):
    """Progress information for a triage job."""

    phase: str
    current_step: int
    total_steps: int
    percentage: float
    message: str


class TriageStartResponse(BaseModel):
    """Response when starting a triage job."""

    job_id: str
    status: str
    photo_count: int
    credits_deducted: int
    estimated_grids: int


class TriageStatusResponse(BaseModel):
    """Response for triage job status."""

    job_id: str
    status: str
    progress: TriageProgress | None
    total_input: int
    pass1_survivors: int
    final_selected: int
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class SelectedPhoto(BaseModel):
    """A photo selected by triage."""

    id: str
    original_filename: str
    storage_path: str
    thumbnail_url: str | None = None


class TriageResultsResponse(BaseModel):
    """Response with triage results."""

    job_id: str
    status: str
    selected_photos: list[SelectedPhoto]
    total_input: int
    pass1_survivors: int
    final_selected: int
    target: str
    criteria: str


class ProceedRequest(BaseModel):
    photo_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_PHOTOS)


class ProceedResponse(BaseModel):
    """Keep queued_count for clients that predate synchronous scoring."""

    scored_count: int
    queued_count: int
    credits_deducted: int


# --- Endpoints ---


class TriageHealthResponse(BaseModel):
    """Health check response for triage service."""

    status: str
    version: str
    streaming_enabled: bool


@router.get("/health", response_model=TriageHealthResponse)
async def triage_health():
    """Health check endpoint for triage service.

    Returns service status and version info. No authentication required.
    Useful for waking up Render's free tier and verifying deployment.
    """
    return TriageHealthResponse(
        status="ok",
        version="2.0.0",  # Version 2 = streaming thumbnail processing
        streaming_enabled=True,
    )


class ActiveJobSummary(BaseModel):
    """Summary of an active triage job."""

    job_id: str
    status: str
    total_input: int
    progress_percentage: float
    phase: str
    created_at: datetime


class ActiveJobsResponse(BaseModel):
    """Response listing active triage jobs."""

    jobs: list[ActiveJobSummary]


@router.get("/active", response_model=ActiveJobsResponse)
async def get_active_jobs(
    user: CurrentUser,
    supabase: SupabaseClient,
    include_completed: bool = False,
):
    """Get active jobs and optionally selections that have not yet expired.

    Returns:
        List of active job summaries.
    """
    triage_service = TriageService(supabase)
    jobs = await triage_service.get_active_jobs(user.id, include_completed)

    summaries = []
    for job in jobs:
        current = job.get("current_step", 0)
        total = job.get("total_steps", 1)
        percentage = (current / total * 100) if total > 0 else 0
        if job["status"] == "completed":
            percentage = 100

        summaries.append(
            ActiveJobSummary(
                job_id=job["id"],
                status=job["status"],
                total_input=job.get("total_input", 0),
                progress_percentage=percentage,
                phase=job.get("phase", "pending"),
                created_at=job["created_at"],
            )
        )

    return ActiveJobsResponse(jobs=summaries)


class StorageFileInfo(BaseModel):
    original_name: str
    storage_path: str
    size: int = Field(gt=0, le=MAX_FILE_SIZE)


class StartFromStorageRequest(BaseModel):
    job_id: uuid.UUID
    files: list[StorageFileInfo] = Field(min_length=1, max_length=MAX_PHOTOS)
    target: str = "10%"
    criteria: str = "standout"
    passes: int = 2


def _validate_config(count: int, passes: int, target: str) -> None:
    if not 1 <= count <= MAX_PHOTOS:
        raise HTTPException(400, f"Choose between 1 and {MAX_PHOTOS} photos.")
    if passes not in (1, 2):
        raise HTTPException(400, "Passes must be 1 or 2")
    try:
        valid = (
            (0 < float(target[:-1]) <= 100)
            if target.endswith("%")
            else (0 < int(target) <= MAX_PHOTOS)
        )
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(400, "Choose a positive photo count or percentage up to 100%.")


@router.post("/start", response_model=TriageStartResponse)
async def start_triage(
    user: CurrentUser,
    supabase: SupabaseClient,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    target: str = Form(default="10%"),
    criteria: str = Form(default="standout"),
    passes: int = Form(default=2),
):
    """Upload originals one at a time, then use the same flow as the web client."""
    _validate_config(len(files), passes, target)
    if any(file.content_type not in IMAGE_EXTENSIONS for file in files):
        raise HTTPException(400, "Use JPEG, PNG, WebP or HEIF photos.")
    job_id = uuid.uuid4()
    uploaded: list[StorageFileInfo] = []
    bucket = supabase.storage.from_("photos")
    try:
        for file in files:
            content = await file.read(MAX_FILE_SIZE + 1)
            if not 0 < len(content) <= MAX_FILE_SIZE:
                raise HTTPException(400, "Photos must be nonempty and at most 50 MB each.")
            ext = IMAGE_EXTENSIONS[file.content_type]
            path = f"triage/{user.id}/{job_id}/{uuid.uuid4()}.{ext}"
            await asyncio.to_thread(
                bucket.upload, path, content, {"content-type": file.content_type}
            )
            uploaded.append(
                StorageFileInfo(
                    original_name=file.filename or f"photo.{ext}",
                    storage_path=path,
                    size=len(content),
                )
            )
        request = StartFromStorageRequest(
            job_id=job_id, files=uploaded, target=target, criteria=criteria, passes=passes
        )
        return await start_triage_from_storage(request, user, supabase, background_tasks)
    except Exception:
        if uploaded:
            await _remove_temporary_photos(supabase, [item.storage_path for item in uploaded])
        raise


@router.post("/start-from-storage", response_model=TriageStartResponse)
async def start_triage_from_storage(
    request: StartFromStorageRequest,
    user: CurrentUser,
    supabase: SupabaseClient,
    background_tasks: BackgroundTasks,
):
    """Create one owned job and insert the full manifest before charging."""
    count = len(request.files)
    _validate_config(count, request.passes, request.target)
    job_id = str(request.job_id)
    prefix = f"triage/{user.id}/{job_id}/"
    for item in request.files:
        filename = item.storage_path.removeprefix(prefix)
        if filename == item.storage_path or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", filename
        ):
            raise HTTPException(403, "Invalid storage path for this job.")
    if len({item.storage_path for item in request.files}) != count:
        raise HTTPException(400, "A temporary photo was listed more than once.")

    credits = calculate_triage_credits(count)
    job = supabase.table("triage_jobs").insert(
        {
            "id": job_id,
            "user_id": user.id,
            "status": "pending",
            "phase": "uploading",
            "target": request.target,
            "criteria": request.criteria,
            "passes": request.passes,
            "total_input": count,
            "credits_deducted": credits,
        }
    )
    try:
        await asyncio.to_thread(job.execute)
    except APIError as exc:
        if exc.code == "23505":
            raise HTTPException(409, "This job already exists. Resume it from Triage.") from exc
        raise

    try:
        manifest = supabase.table("triage_photos").insert(
            [
                {
                    "job_id": job_id,
                    "original_filename": item.original_name,
                    "storage_path": item.storage_path,
                    "file_size": item.size,
                    "input_index": index,
                }
                for index, item in enumerate(request.files)
            ]
        )
        await asyncio.to_thread(manifest.execute)
        await CreditService(supabase).deduct_credit(user.id, credits)
    except Exception as exc:
        cleanup = supabase.table("triage_jobs").delete().eq("id", job_id).eq("user_id", user.id)
        await asyncio.to_thread(cleanup.execute)
        if isinstance(exc, InsufficientCreditsError):
            raise HTTPException(
                402, f"Insufficient credits: need {exc.required}, have {exc.available}"
            ) from exc
        raise

    coarse = (count + 399) // 400
    fine = (int(count * 0.25) + 15) // 16 if request.passes == 2 else 0
    background_tasks.add_task(run_triage_background, supabase, job_id, user.id, credits)
    return TriageStartResponse(
        job_id=job_id,
        status="processing",
        photo_count=count,
        credits_deducted=credits,
        estimated_grids=coarse + fine,
    )


async def run_triage_background(
    supabase: SupabaseClient,
    job_id: str,
    user_id: str,
    credits_deducted: int,
):
    """Background task to run triage processing."""
    logger.info(f"[TRIAGE-BG] Starting background task for job {job_id}")

    triage_service = TriageService(supabase)
    if not await triage_service.claim_job(job_id, user_id):
        return
    credit_service = CreditService(supabase)

    try:
        await triage_service.run_triage(job_id, user_id)
        logger.info(f"[TRIAGE-BG] Completed job {job_id}")
    except Exception:
        logger.exception("Triage failed for job %s", job_id)
        # Refund credits on failure
        try:
            await credit_service.refund_credit(user_id, credits_deducted)
            logger.info(f"[TRIAGE-BG] Refunded {credits_deducted} credits for job {job_id}")
        except Exception as refund_err:
            logger.error(f"[TRIAGE-BG] Failed to refund credits: {refund_err}")
    finally:
        triage_service.close()


# ==============================================================================
# Internal Endpoints (for Edge Function / background workers)
# ==============================================================================


class InternalProcessRequest(BaseModel):
    """Request body for internal triage processing."""

    job_id: str
    user_id: str


class InternalProcessResponse(BaseModel):
    """Response from internal triage processing."""

    success: bool
    job_id: str
    error: str | None = None


@router.post(
    "/internal/process",
    response_model=InternalProcessResponse,
    dependencies=[Depends(require_internal_key)],
)
async def internal_process_triage(
    request: InternalProcessRequest,
    background_tasks: BackgroundTasks,
    supabase: SupabaseClient,
):
    """Start an eligible job from a configured worker."""
    job_id = request.job_id
    user_id = request.user_id

    # Verify job exists
    result = (
        supabase.table("triage_jobs").select("*").eq("id", job_id).eq("user_id", user_id).execute()
    )

    if not result.data:
        return InternalProcessResponse(
            success=False,
            job_id=job_id,
            error="Triage job not found",
        )

    job = result.data[0]

    # Check job is in correct state
    if job["status"] != "processing":
        return InternalProcessResponse(
            success=False,
            job_id=job_id,
            error=f"Job not in processing state: {job['status']}",
        )

    credits_deducted = job.get("credits_deducted", 0)

    # Start background processing
    background_tasks.add_task(
        run_triage_background,
        supabase,
        job_id,
        user_id,
        credits_deducted,
    )

    return InternalProcessResponse(
        success=True,
        job_id=job_id,
    )


async def _remove_temporary_photos(supabase: SupabaseClient, paths: list[str]) -> None:
    bucket = supabase.storage.from_("photos")
    for start in range(0, len(paths), 500):
        await asyncio.to_thread(bucket.remove, paths[start : start + 500])


class InternalCleanupResponse(BaseModel):
    """Response from internal cleanup of expired triage jobs."""

    jobs_cleaned: int
    jobs_skipped: int
    files_deleted: int


@router.post(
    "/internal/cleanup",
    response_model=InternalCleanupResponse,
    dependencies=[Depends(require_internal_key)],
)
async def internal_cleanup_expired(
    supabase: SupabaseClient,
):
    """Clean up expired triage jobs: delete storage files then DB records.

    This endpoint replaces the old SQL-only cleanup_expired_triage_jobs() which
    could not delete Supabase Storage files, leaving orphaned files.

    Order of operations per job:
    1. Query expired jobs with storage paths via get_expired_triage_jobs()
    2. Delete storage files (treat 404 as success)
    3. Only delete DB row after all storage files are cleaned
    4. Skip jobs where storage deletion fails (retried on next run)
    """
    # Storage paths in a single large job can span several PostgREST pages.
    # Collect them before deleting any row, which would move the next offset.
    jobs: dict[str, list[str]] = defaultdict(list)
    offset = 0
    while True:
        page = (
            supabase.rpc("get_expired_triage_jobs")
            .order("job_id")
            .order("storage_path")
            .range(offset, offset + 499)
        )
        rows = (await asyncio.to_thread(page.execute)).data or []
        for row in rows:
            paths = jobs[row["job_id"]]
            if row["storage_path"]:
                paths.append(row["storage_path"])
        if len(rows) < 500:
            break
        offset += len(rows)

    jobs_cleaned = 0
    jobs_skipped = 0
    files_deleted = 0

    for job_id, paths in jobs.items():
        # Delete storage files for this job
        storage_ok = True
        job_files_deleted = 0

        if paths:
            try:
                await _remove_temporary_photos(supabase, paths)
                job_files_deleted = len(paths)
            except Exception as e:
                error_msg = str(e).lower()
                # Treat "not found" / 404 as success (file already gone)
                if "not found" in error_msg or "404" in error_msg:
                    job_files_deleted = len(paths)
                else:
                    logger.warning("Storage cleanup failed for job %s: %s", job_id, e)
                    storage_ok = False

        if not storage_ok:
            jobs_skipped += 1
            continue

        # All storage files cleaned (or none existed) — safe to delete DB row
        try:
            supabase.table("triage_jobs").delete().eq("id", job_id).execute()
            jobs_cleaned += 1
            files_deleted += job_files_deleted
        except Exception as e:
            logger.warning("DB cleanup failed for job %s: %s", job_id, e)
            jobs_skipped += 1

    return InternalCleanupResponse(
        jobs_cleaned=jobs_cleaned,
        jobs_skipped=jobs_skipped,
        files_deleted=files_deleted,
    )


@router.get("/{job_id}/status", response_model=TriageStatusResponse)
async def get_triage_status(
    job_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Get the status of a triage job.

    Args:
        job_id: The triage job ID.

    Returns:
        Current status and progress information.
    """
    triage_service = TriageService(supabase)
    job = await triage_service.get_job(job_id, user.id)

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Triage job not found",
        )

    # Build progress info
    progress = None
    if job["status"] == "processing":
        current = job.get("current_step", 0)
        total = job.get("total_steps", 1)
        phase = job.get("phase", "processing")

        phase_messages = {
            "uploading": "Uploading photos...",
            "grid_generation": "Generating grids...",
            "coarse_pass": f"Coarse selection: grid {current}/{total}",
            "fine_pass": f"Fine selection: grid {current}/{total}",
            "complete": "Complete",
        }

        progress = TriageProgress(
            phase=phase,
            current_step=current,
            total_steps=total,
            percentage=(current / total * 100) if total > 0 else 0,
            message=phase_messages.get(phase, "Processing..."),
        )

    return TriageStatusResponse(
        job_id=job_id,
        status=job["status"],
        progress=progress,
        total_input=job.get("total_input", 0),
        pass1_survivors=job.get("pass1_survivors", 0),
        final_selected=job.get("final_selected", 0),
        error_message=job.get("error_message"),
        created_at=job["created_at"],
        completed_at=job.get("completed_at"),
    )


@router.get("/{job_id}/results", response_model=TriageResultsResponse)
async def get_triage_results(
    job_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Get the results of a completed triage job.

    Args:
        job_id: The triage job ID.

    Returns:
        List of selected photos with metadata.
    """
    triage_service = TriageService(supabase)
    job = await triage_service.get_job(job_id, user.id)

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Triage job not found",
        )

    if job["status"] not in ("completed", "failed"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Triage not complete. Status: {job['status']}",
        )

    # Get selected photos
    photos = await triage_service.get_job_photos(job_id, selected_only=True)

    urls = await asyncio.to_thread(photo_urls, supabase, photos)
    selected_photos = [
        SelectedPhoto(
            id=photo["id"],
            original_filename=photo["original_filename"],
            storage_path=photo["storage_path"],
            thumbnail_url=urls.get(photo["storage_path"]),
        )
        for photo in photos
    ]

    return TriageResultsResponse(
        job_id=job_id,
        status=job["status"],
        selected_photos=selected_photos,
        total_input=job.get("total_input", 0),
        pass1_survivors=job.get("pass1_survivors", 0),
        final_selected=job.get("final_selected", 0),
        target=job.get("target", "10%"),
        criteria=job.get("criteria", "standout"),
    )


@router.post("/{job_id}/proceed", response_model=ProceedResponse)
async def proceed_to_scoring(
    job_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
    request: ProceedRequest | list[uuid.UUID] | None = None,
):
    """Save selected photos in the permanent library and review each cache miss.

    An omitted body selects all photos. Accept the original bare list as well
    as the current object. Validate the entire selection before charging.
    """
    service = TriageService(supabase)
    job = await service.get_job(job_id, user.id)
    if not job:
        raise HTTPException(404, "Triage job not found")
    if job["status"] != "completed":
        raise HTTPException(400, "Triage must be completed before scoring")

    ids = request.photo_ids if isinstance(request, ProceedRequest) else request
    if ids is not None and (not ids or len(ids) != len(set(ids))):
        raise HTTPException(400, "Choose one or more distinct photos.")
    photos = await service.get_job_photos(
        job_id, selected_only=True, photo_id=str(ids[0]) if ids and len(ids) == 1 else None
    )
    if ids is not None:
        selected = {photo["id"]: photo for photo in photos}
        if any(str(key) not in selected for key in ids):
            raise HTTPException(404, "A photo is missing from this selection.")
        photos = [selected[str(key)] for key in ids]
    if not photos:
        raise HTTPException(400, "No photos to score")

    charged = 0
    for photo in photos:
        original = await download_photo(supabase, photo["storage_path"])
        saved, content = await asyncio.to_thread(
            save_library_photo, supabase, user.id, original, photo["original_filename"]
        )
        if not saved.already_scored:
            result = await score_library_photo(supabase, user.id, saved.id, content)
            charged += int(not result.cached)

    return ProceedResponse(
        scored_count=len(photos), queued_count=len(photos), credits_deducted=charged
    )


def _archive_name(original: str, used: set[str]) -> str:
    """Keep all originals even if different folders used the same filename."""
    name = (
        re.sub(r'[<>:"|?*\x00-\x1f]', "_", original.replace("\\", "/").split("/")[-1]).strip(". ")
        or "photo"
    )
    path = PurePosixPath(name)
    index = 1
    while name.casefold() in used:
        index += 1
        name = f"{path.stem} ({index}){path.suffix}"
    used.add(name.casefold())
    return name


@router.get("/{job_id}/download")
async def download_selected(
    job_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Download selected photos as a ZIP file.

    Args:
        job_id: The triage job ID.

    Returns:
        ZIP file containing selected photos.
    """
    triage_service = TriageService(supabase)
    job = await triage_service.get_job(job_id, user.id)

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Triage job not found",
        )

    if job["status"] != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Triage must be completed before downloading",
        )

    # Get selected photos
    photos = await triage_service.get_job_photos(job_id, selected_only=True)

    if not photos:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No photos to download",
        )

    # Finish the entire archive before returning 200. Spill large jobs to disk.
    archive = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    used: set[str] = set()
    try:
        with zipfile.ZipFile(archive, "w") as zip_file:
            for photo in photos:
                content = await download_photo(supabase, photo["storage_path"])
                name = _archive_name(photo["original_filename"], used)
                await asyncio.to_thread(zip_file.writestr, name, content)
        archive.seek(0)
    except BaseException:
        archive.close()
        raise

    return StreamingResponse(
        iter(lambda: archive.read(256 * 1024), b""),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename=triage_{job_id[:8]}_selected.zip"},
        background=BackgroundTask(archive.close),
    )


class AnalyzeGridRequest(BaseModel):
    """Request to analyze a single grid image (for desktop client)."""

    grid_base64: str
    pass_type: str  # "coarse" or "fine"
    criteria: str
    target: str
    photo_count: int  # Number of photos being triaged (for credit calculation)


class AnalyzeGridResponse(BaseModel):
    """Response with selected coordinates from grid analysis."""

    coordinates: list[tuple[int, int]]
    credits_deducted: int


@router.post("/analyze-grid", response_model=AnalyzeGridResponse)
async def analyze_grid_endpoint(
    request: AnalyzeGridRequest,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Analyze a grid image and return selected coordinates (for desktop client).

    Desktop generates grids locally and sends them here for AI analysis.
    This avoids needing OpenRouter API key on desktop and uses user's credits instead.

    Args:
        request: Grid image (base64) and parameters.
        user: Authenticated user.
        supabase: Supabase client.

    Returns:
        Selected coordinates and credits deducted.
    """
    # Calculate credits needed (1 credit per ~100 photos being triaged)
    credits_needed = max(1, request.photo_count // 100)

    # Deduct credits
    credit_service = CreditService(supabase)
    try:
        await credit_service.deduct_credit(user.id, credits_needed)
    except InsufficientCreditsError as e:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Insufficient credits: need {e.required}, have {e.available}",
        )

    # Analyze grid using triage service
    triage_service = TriageService(supabase)

    try:
        coordinates = await triage_service.analyze_grid_from_base64(
            grid_base64=request.grid_base64,
            pass_type=request.pass_type,
            criteria=request.criteria,
            target=request.target,
        )

        return AnalyzeGridResponse(
            coordinates=coordinates,
            credits_deducted=credits_needed,
        )
    except Exception as e:
        # Refund credits on failure
        await credit_service.refund_credit(user.id, credits_needed)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Grid analysis failed: {str(e)}",
        )
    finally:
        triage_service.close()


@router.delete("/{job_id}")
async def cancel_triage(
    job_id: str,
    user: CurrentUser,
    supabase: SupabaseClient,
):
    """Cancel a triage job and clean up resources.

    Args:
        job_id: The triage job ID.

    Returns:
        Success message.
    """
    triage_service = TriageService(supabase)
    job = await triage_service.get_job(job_id, user.id)

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Triage job not found",
        )

    # Update status to cancelled
    await triage_service.update_job_status(job_id, status="cancelled")

    photos = await triage_service.get_job_photos(job_id)
    try:
        await _remove_temporary_photos(supabase, [photo["storage_path"] for photo in photos])
    except Exception:
        logger.warning("Will retry storage cleanup after expiry for job %s", job_id)
        return {"message": "Triage cancelled. Storage cleanup pending."}

    # Delete job (cascade deletes photos)
    supabase.table("triage_jobs").delete().eq("id", job_id).execute()

    return {"message": "Triage job cancelled and cleaned up"}
