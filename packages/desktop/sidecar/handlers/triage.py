"""Shortlist local photos by cached scores or opt-in AI contact sheets."""

import asyncio
import base64
import logging
import math
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException
from PIL import Image
from pydantic import BaseModel, Field

from photo_score.config import get_default_config
from photo_score.inference.image_utils import (
    encode_image_base64,
    load_and_preprocess_image,
)
from photo_score.inference.quick import QuickClient
from photo_score.ingestion.discover import discover_images
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.grid import GridGenerator, create_fine_grid_generator
from photo_score.triage.local import (
    CRITERIA,
    photo_scores,
    rating,
    shortlist,
    unique_photos,
)
from photo_score.triage.prompts import (
    build_coarse_prompt,
    build_fine_prompt,
    get_criteria_description,
)
from photo_score.triage.selector import TriageSelector, interleave

from .auth import get_auth_token
from .copying import copy_originals
from .local_ai import local_ai

router = APIRouter()


class TriageConfig(BaseModel):
    """Configuration for a triage job."""

    mode: Literal["quick", "local", "account", "openrouter"] = "quick"
    directory: str = Field(..., description="Directory to scan for images")
    target: str = Field(
        default="10%", description="Selection target (e.g., '10%' or '50')"
    )
    criteria: str = Field(default="standout", description="Selection criteria")
    passes: int = Field(default=2, ge=1, le=2, description="Number of passes")

    @property
    def on_device(self) -> bool:
        return self.mode in ("quick", "local")


class TriageStartResponse(BaseModel):
    """Response when starting a triage job."""

    job_id: str
    status: str
    photo_count: int
    estimated_grids: int


class TriageProgress(BaseModel):
    """Progress information for a triage job."""

    phase: str
    current_step: int
    total_steps: int
    percentage: float
    message: str


class TriageStatusResponse(BaseModel):
    """Response for triage job status."""

    job_id: str
    status: str
    progress: TriageProgress | None
    total_input: int
    pass1_survivors: int
    final_selected: int
    error_message: str | None


class TriagePhoto(BaseModel):
    """A photo selected by triage."""

    image_id: str
    file_path: str
    filename: str
    thumbnail: str | None = None  # base64 encoded
    rating: float | None = None


class TriageResultsResponse(BaseModel):
    """Response with triage results."""

    job_id: str
    status: str
    selected_photos: list[TriagePhoto]
    total_input: int
    pass1_survivors: int
    final_selected: int
    target: str
    criteria: str


async def analyze_grid_via_cloud(
    grid_base64: str,
    pass_type: str,
    criteria: str,
    target: str,
    photo_count: int,
    auth_token: str,
) -> list[tuple[int, int]]:
    """Analyze grid by calling cloud API (uses user's credits)."""
    from .cloud_client import CLOUD_API_URL

    api_url = CLOUD_API_URL

    payload = {
        "grid_base64": grid_base64,
        "pass_type": pass_type,
        "criteria": criteria,
        "target": target,
        "photo_count": photo_count,
    }

    headers = {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{api_url}/api/triage/analyze-grid",
            json=payload,
            headers=headers,
        )

        if response.status_code == 402:
            raise RuntimeError("Insufficient credits for triage")
        elif response.status_code == 401:
            raise RuntimeError("Not authenticated - please log in")
        elif response.status_code != 200:
            raise RuntimeError(f"Cloud triage failed (HTTP {response.status_code})")

        result = response.json()
        return result["coordinates"]


@dataclass
class Job:
    config: TriageConfig
    records: list[ImageRecord]
    target: int
    status: str = "pending"
    progress: TriageProgress | None = None
    error: str | None = None
    survivors: int = 0
    picks: list[ImageRecord] = field(default_factory=list)
    ratings: dict[str, float] = field(default_factory=dict)

    def advance(self, phase: str, done: int, total: int, message: str) -> None:
        percentage = done * 100 / total
        if not self.config.on_device and self.config.passes == 2:
            percentage = percentage / 2 + (50 if phase == "fine" else 0)
        self.progress = TriageProgress(
            phase=phase,
            current_step=done,
            total_steps=total,
            percentage=percentage,
            message=message,
        )


_triage_jobs: dict[str, Job] = {}


def _get_job(job_id: str, completed: bool = False) -> Job:
    job = _triage_jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Triage job not found")
    if completed and job.status != "completed":
        raise HTTPException(400, "Triage not complete")
    return job


def _parse_target(target: str, total: int) -> int:
    try:
        if target.endswith("%"):
            percent = float(target[:-1])
            if 0 < percent <= 100:
                return max(1, int(total * percent / 100))
        elif int(target) > 0:
            return min(total, int(target))
    except ValueError:
        pass
    raise HTTPException(400, "Use a positive count or a percentage up to 100%")


@router.post("/start", response_model=TriageStartResponse)
async def start_triage(config: TriageConfig, background_tasks: BackgroundTasks):
    directory = Path(config.directory)
    if not directory.is_dir():
        raise HTTPException(400, "Select a photo directory")
    if config.mode == "account" and not get_auth_token():
        raise HTTPException(401, "Log in for account triage or choose local estimates.")
    if config.mode == "openrouter" and not os.getenv("OPENROUTER_API_KEY"):
        raise HTTPException(
            400, "Add an OpenRouter key in Settings or choose local estimates."
        )

    if config.on_device and config.criteria not in CRITERIA:
        raise HTTPException(400, "Choose Standout, Technical Quality or Portfolio.")
    records = unique_photos(await asyncio.to_thread(discover_images, directory))
    if not 1 <= len(records) <= 2000:
        raise HTTPException(400, "Choose a folder with 1 to 2,000 distinct photos.")
    target = _parse_target(config.target, len(records))
    grids = 0
    if not config.on_device:
        grids = math.ceil(len(records) / 400)
        if config.passes == 2:
            grids += math.ceil(min(target * 2.5, len(records)) / 16)

    # Keep one active job and discard past results when starting the next one.
    if any(job.status in ("pending", "processing") for job in _triage_jobs.values()):
        raise HTTPException(409, "Triage is already running")
    _triage_jobs.clear()
    job_id = str(uuid.uuid4())
    job = Job(config, records, target)
    _triage_jobs[job_id] = job
    background_tasks.add_task(run_triage_background, job)
    return TriageStartResponse(
        job_id=job_id,
        status="processing",
        photo_count=len(records),
        estimated_grids=grids,
    )


async def _rank_local(job: Job) -> list[ImageRecord]:
    client = local_ai if job.config.mode == "local" else QuickClient()
    pipeline = ScoringPipeline(get_default_config(), Cache(), client)
    scored = await asyncio.to_thread(
        photo_scores,
        job.records,
        pipeline,
        progress=lambda i, total: job.advance(
            "local", i, total, f"Scoring photo {i + 1} of {total}"
        ),
        cancelled=lambda: job.status == "cancelled",
    )
    job.survivors = len(scored)
    records = {record.image_id: record for record in job.records}
    picks = shortlist(scored, job.config.criteria, job.target)
    job.ratings = {r.image_id: rating(r, job.config.criteria) for r in picks}
    return [records[r.image_id] for r in picks]


async def _grid_pass(
    job: Job, paths: list[Path], fine: bool, selector: TriageSelector | None
) -> list[Path]:
    generator = create_fine_grid_generator() if fine else GridGenerator()
    size = generator.grid_size**2
    phase = "fine" if fine else "coarse"
    target = (
        job.target if fine or job.config.passes == 1 else math.ceil(job.target * 2.5)
    )
    percentage = min(100, 100 * target / len(paths))
    batches = math.ceil(len(paths) / size)
    picks = []
    for i in range(batches):
        if job.status == "cancelled":
            return []
        job.advance(phase, i, batches, f"Reviewing {phase} grid {i + 1} of {batches}")
        batch = paths[i * size : (i + 1) * size]
        (grid,) = await asyncio.to_thread(generator.generate_grids, batch)
        with grid.grid_image:
            if job.status == "cancelled":
                return []
            if selector:
                prompt = (build_fine_prompt if fine else build_coarse_prompt)(
                    grid.rows,
                    grid.cols,
                    grid.coord_range,
                    grid.total_photos,
                    percentage,
                    job.config.criteria,
                )
                selected = await asyncio.to_thread(selector.select_grid, grid, prompt)
            else:
                token = get_auth_token()
                if not token:
                    raise RuntimeError("Account session ended. Log in to continue.")
                data = base64.b64encode(generator.grid_to_bytes(grid)).decode("ascii")
                coords = await analyze_grid_via_cloud(
                    data,
                    phase,
                    get_criteria_description(job.config.criteria),
                    f"{percentage:.1f}%",
                    grid.total_photos,
                    token,
                )
                labels = {
                    f"{chr(65 + row)}{col + 1}"
                    for row, col in coords
                    if 0 <= row < grid.rows and 0 <= col < grid.cols
                }
                selected = [
                    path
                    for coord, path in grid.coord_to_path.items()
                    if coord in labels
                ]
            if not selected:
                raise RuntimeError(
                    "No matching grid coordinates returned by the model."
                )
            picks.append(selected)
    return interleave(picks)[:target]


async def run_triage_background(job: Job):
    if job.status == "cancelled":
        return
    job.status = "processing"
    selector = None
    try:
        if job.config.on_device:
            picks = await _rank_local(job)
        else:
            if job.config.mode == "openrouter":
                selector = TriageSelector(api_key=os.getenv("OPENROUTER_API_KEY"))
            records = {record.file_path: record for record in job.records}
            paths = await _grid_pass(job, list(records), False, selector)
            job.survivors = len(paths)
            if (
                job.config.passes == 2
                and len(paths) > job.target
                and job.status != "cancelled"
            ):
                paths = await _grid_pass(job, paths, True, selector)
            picks = [records[path] for path in paths[: job.target]]
        if job.status != "cancelled":
            if not picks:
                raise RuntimeError("No usable photos were scored.")
            job.picks = picks
            job.status = "completed"
    except Exception as exc:
        if job.status != "cancelled":
            logging.getLogger(__name__).exception("Triage failed")
            job.status = "failed"
            job.error = str(exc)
    finally:
        if selector:
            selector.close()


@router.get("/{job_id}/status", response_model=TriageStatusResponse)
def get_triage_status(job_id: str):
    job = _get_job(job_id)
    return TriageStatusResponse(
        job_id=job_id,
        status=job.status,
        progress=job.progress if job.status == "processing" else None,
        total_input=len(job.records),
        pass1_survivors=job.survivors,
        final_selected=len(job.picks),
        error_message=job.error,
    )


@router.get("/{job_id}/results", response_model=TriageResultsResponse)
def get_triage_results(job_id: str):
    job = _get_job(job_id, completed=True)
    photos = []
    preview_size = 640 if len(job.picks) <= 3 else 240
    for record in job.picks:
        thumbnail = None
        try:
            with load_and_preprocess_image(record.file_path, preview_size) as image:
                thumbnail, _ = encode_image_base64(image, 80)
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
        photos.append(
            TriagePhoto(
                image_id=record.image_id,
                file_path=str(record.file_path),
                filename=record.filename,
                thumbnail=thumbnail,
                rating=job.ratings.get(record.image_id),
            )
        )
    return TriageResultsResponse(
        job_id=job_id,
        status=job.status,
        selected_photos=photos,
        total_input=len(job.records),
        pass1_survivors=job.survivors,
        final_selected=len(photos),
        target=job.config.target,
        criteria=job.config.criteria,
    )


@router.delete("/{job_id}")
async def cancel_triage(job_id: str):
    job = _get_job(job_id)
    job.status = "cancelled"
    del _triage_jobs[job_id]
    return {"message": "Triage job cancelled"}


@router.post("/{job_id}/copy-selected")
def copy_selected_photos(
    job_id: str, destination: str, selected_ids: list[str] | None = None
):
    """Only copy checked results. Never overwrite an original or follow a destination link."""
    job = _get_job(job_id, completed=True)
    wanted = (
        set(selected_ids)
        if selected_ids is not None
        else {p.image_id for p in job.picks}
    )
    files = {r.file_path: r.image_id for r in job.picks if r.image_id in wanted}
    return copy_originals(files, Path(destination))
