"""Shortlist local photos by cached scores or opt-in AI contact sheets."""

import asyncio
import base64
import logging
import math
import os
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException
from PIL import Image
from pydantic import BaseModel, Field

from photo_score.config import get_default_config
from photo_score.inference.errors import LocalInferenceError
from photo_score.inference.image_utils import encode_image_base64
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.ingestion.discover import discover_images
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.cache import Cache, TestIssue
from photo_score.storage.models import ImageRecord, PhotoChangedError
from photo_score.triage import blind, repeats, travel
from photo_score.triage.collections import (
    Collection,
    collections,
    layout_id,
    rank_collections,
    trial_hash,
)
from photo_score.triage.comparison import (
    CombinedShortlists,
    ComparisonRow,
    cached_reviews,
    comparison_details,
    comparison_methods,
    library_name,
    ranking_name,
    score_comparison,
)
from photo_score.triage.grid import GridGenerator, create_fine_grid_generator
from photo_score.triage.keepers import KeeperReport
from photo_score.triage.local import (
    CRITERIA,
    folder_sets,
    ratings_from_reviews,
    review_ratings,
    unique_photos,
)
from photo_score.triage.prompts import (
    build_coarse_prompt,
    build_fine_prompt,
    get_criteria_description,
)
from photo_score.triage.reference import (
    check_separate_folders,
    collection_digest,
    collection_id,
    contains_directory,
    folder_keepers,
    read_strongest,
    reference_for,
    validate_keepers,
)
from photo_score.triage.selection import (
    KEEPER_MODES,
    QWEN_VISION_MODES,
    SCENE_MODES,
    TRAVEL_MODES,
    VISUAL_PASS_NAMES,
    check_visual_cache,
    keeper_ratings,
)
from photo_score.triage.selector import TriageSelector, interleave
from photo_score.triage.summary import SummaryGroup, keeper_summary

from .auth import get_auth_token
from .copying import CopyRequest, copy_originals
from .inference import Backend, cached_attributes
from .local_ai import curator, local_ai, qwen_vision, scene_models, siglip
from .review_session import DeliveredTest
from .photos import display_image

router = APIRouter()


class LibraryScores(BaseModel):
    """The full scored library, including the grid's current weight slider."""

    backend: Backend
    weight: int = Field(ge=0, le=100, strict=True)
    scores: dict[str, Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]] = (
        Field(min_length=1, max_length=2000)
    )

    def validate_scores(self, records: list[ImageRecord]) -> None:
        """Check the snapshot against the cache before starting any comparisons."""
        stale = "Library scores changed. Refresh the folder and try again."
        if set(self.scores) != {r.image_id for r in records}:
            raise HTTPException(409, stale)
        reducer = ScoringReducer(get_default_config())
        cache = Cache()
        for key, value in self.scores.items():
            attrs = cached_attributes(cache, key, self.backend)
            if attrs is None:
                raise HTTPException(409, stale)
            # Custom weights in the grid retain precision until display. The
            # default weight uses the exact two-decimal score from the engine.
            expected = (
                reducer.compute_scores(key, "", attrs).final_score
                if self.weight == 60
                else reducer.weighted_score(attrs, self.weight)
            )
            if not math.isclose(value, expected, rel_tol=0, abs_tol=1e-10):
                raise HTTPException(409, stale)


class TriageConfig(BaseModel):
    """Configuration for a triage job."""

    mode: Literal[
        "library",
        "quick",
        "local",
        "apple",
        "apple-highlights",
        "apple-editor",
        "apple-siglip",
        "apple-siglip-qwen",
        "apple-scenes",
        "apple-five",
        "apple-curator",
        "curator",
        "account",
        "openrouter",
    ] = "quick"
    library: LibraryScores | None = None
    # Keep the grid snapshot in the active local job across renderer reloads.
    # Only 'library' supplies ratings. This snapshot is for display alone.
    compare_library: LibraryScores | None = None
    directory: str = Field(..., description="Directory to scan for images")
    target: str = Field(
        default="10%", description="Selection target (e.g., '10%' or '50')"
    )
    criteria: str = Field(default="standout", description="Selection criteria")
    passes: int = Field(default=2, ge=1, le=2, description="Number of passes")
    group_similar: bool = False
    per_folder: bool = False
    layout_id: str | None = None
    include_builtins: bool = False
    include_curator: bool = False
    include_qwen: bool = False
    saved_only: bool = False
    keeper_folder: Path | None = None
    keeper_folder_id: str | None = None
    other_edits_id: str | None = None
    check_blind: bool = False
    blind_collection_id: str | None = None

    @property
    def on_device(self) -> bool:
        return self.mode in ("library", "quick", "local", *KEEPER_MODES)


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
    """A photo in the triage result."""

    image_id: str
    file_path: str
    relative_path: str
    filename: str
    thumbnail: str | None = None  # base64 encoded
    rating: float | None = None


class FolderResult(BaseModel):
    """IDs reference the parent photo list without repeating previews or file paths."""

    name: str
    image_ids: list[str]
    target: int
    keeper_report: KeeperReport | None = None
    saved_rankings: list[ComparisonRow] = Field(default_factory=list)
    saved_keeper_ranks: dict[str, dict[str, int]] = Field(default_factory=dict)
    combined_at_30: CombinedShortlists | None = None


class TriageResultsResponse(BaseModel):
    """Response with triage results."""

    job_id: str
    status: str
    selected_photos: list[TriagePhoto]
    remaining_photos: list[TriagePhoto]
    total_input: int
    pass1_survivors: int
    final_selected: int
    target: str
    criteria: str
    keeper_report: KeeperReport | None
    strongest_ids: list[str]
    primary_ranking: str
    folders: list[FolderResult]
    reviewed_extras: list[str]
    review_receipt: str | None = None
    saved_rankings: list[ComparisonRow]
    saved_keeper_ranks: dict[str, dict[str, int]]
    combined_at_30: CombinedShortlists | None
    comparison_notes: list[str]
    exploratory: bool
    test_issue: TestIssue | None
    missed_keepers: list[ImageRecord]
    unscored_photos: list[ImageRecord]
    alternatives: dict[str, list[ImageRecord]]


def _records(
    directory: Path, *, strict: bool = False, per_folder: bool = False
) -> list[ImageRecord]:
    if not directory.is_dir():
        raise HTTPException(400, "Select a photo directory")
    try:
        records = unique_photos(
            discover_images(directory, strict=strict or per_folder),
            separate_folders=per_folder,
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    if not 1 <= len(records) <= 2000:
        raise HTTPException(400, "Choose a folder with 1 to 2,000 distinct photos.")
    return records


@router.get("/folders")
def folder_layout(directory: Path):
    """Show the exact split before requesting any scores or decisions."""
    records = _records(directory, per_folder=True)
    return {
        "layout_id": layout_id(records),
        "folders": [
            {"name": name, "total": len(rows)}
            for name, rows in folder_sets(records).items()
        ],
    }


class BlindReviewRequest(BaseModel):
    directory: Path
    collection_id: str
    keeper_ids: list[str]
    passed_ids: list[str]


class CopyKeepersRequest(BaseModel):
    directory: Path
    collection_id: str
    destination: Path


class KeeperFolderRequest(BaseModel):
    directory: Path
    keeper_folder: Path


class TravelRequest(BaseModel):
    directory: Path | None = None
    edit: travel.Edit = "primary"


def _folder_id(
    records: list[ImageRecord], keepers: list[str], strongest: set[str] | None
) -> str:
    """Bind the preview to the full edit and its optional opening."""
    stamp = f"{collection_id(records)}:{collection_digest(keepers)}"
    return f"{stamp}:{collection_digest(strongest)}" if strongest else stamp


@router.post("/reference/travel")
def open_travel_test(request: TravelRequest):
    """Prepare an offline test without exposing choices or running a ranker."""
    root = request.directory or travel.sample_directory()
    if request.directory is None and not root.is_dir():
        raise HTTPException(
            400,
            "No sample installed. Open a test folder containing Photos and AI picks.",
        )
    try:
        photos, folder = travel.directories(root, request.edit)
        records = _records(photos, per_folder=True)
        keepers = folder_keepers(records, folder)
        strongest = read_strongest(folder, records, keepers)
        trips = travel.validate_trips(records, keepers, strongest=strongest)
        other_edits = (
            travel.OtherEdits.load(photos, folder, records)
            if request.edit == "all"
            else None
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "directory": photos,
        "keeper_folder": folder,
        "trips": trips,
        "total_input": len(records),
        "keeper_count": len(keepers),
        "keeper_folder_id": _folder_id(records, keepers, strongest),
        "layout_id": layout_id(records),
        **({"other_edits_id": other_edits.identity} if other_edits else {}),
    }


@router.post("/reference/folder")
def check_keeper_folder(request: KeeperFolderRequest):
    """Show the matched count before scoring, without exposing any ranking."""
    try:
        check_separate_folders(request.directory, request.keeper_folder)
        records = _records(request.directory, strict=True)
        keepers = folder_keepers(records, request.keeper_folder)
        strongest = read_strongest(request.keeper_folder, records, keepers)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "total_input": len(records),
        "keeper_count": len(keepers),
        "keeper_folder_id": _folder_id(records, keepers, strongest),
    }


class SheetRequest(BaseModel):
    directory: Path
    count: int = Field(ge=4, le=2000)


class PrepareSheets(SheetRequest):
    destination: Path
    shuffle: bool = False


class OpenSheets(SheetRequest):
    packet: Path

    def folder(self) -> Path:
        if (
            self.packet.name == "sheets"
            and not (self.packet / "manifest.json").exists()
        ):
            return self.packet.parent
        return self.packet


class SealSheets(OpenSheets):
    reply: str


@router.post("/reference/sheets")
def prepare_sheets(request: PrepareSheets):
    """Make an isolated folder. Never put source names or ratings on the sheets."""
    if not request.destination.is_dir():
        raise HTTPException(400, "Choose where to save the new test folder.")
    packet = request.destination / f"Blind edit {uuid.uuid4().hex[:8]}"
    try:
        blind.prepare(
            request.directory,
            packet,
            shuffle=request.shuffle,
            expected_count=request.count,
        )
    except blind.EDIT_ERRORS as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"packet": packet, "brief": packet / "sheets" / "BRIEF.md"}


@router.post("/reference/sheets/open")
def open_sheets(request: OpenSheets):
    """Reopen an unfinished test or reuse its verified keeper copies."""
    packet = request.folder()
    try:
        records, ids = blind.reopen(
            request.directory, packet, expected_count=request.count
        )
        if ids is not None:
            strongest = read_strongest(packet / "edit" / "keepers", records, ids)
    except blind.EDIT_ERRORS as exc:
        raise HTTPException(400, str(exc)) from exc
    if ids is None:
        return {"packet": packet, "brief": packet / "sheets" / "BRIEF.md"}
    return {
        "keeper_folder": packet / "edit" / "keepers",
        "total_input": len(records),
        "keeper_count": len(ids),
        "keeper_folder_id": _folder_id(records, ids, strongest),
    }


@router.post("/reference/sheets/seal")
def seal_sheets(request: SealSheets):
    """Seal the first reply separately from the owner's saved choices."""
    try:
        code, numbers = blind.parse_reply(request.reply)
        folder = blind.seal(
            request.directory,
            request.folder(),
            code,
            numbers,
            expected_count=request.count,
        )
    except blind.EDIT_ERRORS as exc:
        raise HTTPException(400, str(exc)) from exc
    matched = check_keeper_folder(
        KeeperFolderRequest(directory=request.directory, keeper_folder=folder)
    )
    return {"keeper_folder": folder, **matched}


@router.get("/reference")
def blind_review(directory: Path):
    """Return all distinct photos in discovery order without scores or favorites."""
    records = _records(directory, strict=True)
    key = collection_id(records)
    cache = Cache()
    saved = cache.get_keepers(key)
    return {
        "collection_id": key,
        "photos": records,
        "saved_count": len(saved) if saved is not None else None,
        "previously_ranked": saved is None
        and cache.has_baseline(key, image_ids=(r.image_id for r in records)),
    }


@router.post("/reference")
def seal_blind_review(request: BlindReviewRequest):
    records = _records(request.directory, strict=True)
    if collection_id(records) != request.collection_id:
        raise HTTPException(409, "The folder changed. Reopen the blind review.")
    try:
        keepers = validate_keepers(records, request.keeper_ids)
        choices = keepers + request.passed_ids
        if len(choices) != len(records) or set(choices) != {
            r.image_id for r in records
        }:
            raise ValueError("Choose keep or pass exactly once for every photo.")
        Cache().save_keepers(request.collection_id, keepers, image_ids=choices)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"saved_count": len(keepers)}


@router.post("/reference/copy")
def copy_keepers(request: CopyKeepersRequest):
    """Export the photographer's sealed picks, independently of any ranking."""
    records = _records(request.directory, strict=True)
    if collection_id(records) != request.collection_id:
        raise HTTPException(409, "The folder changed. Reopen the blind review.")
    try:
        check_separate_folders(request.directory, request.destination)
        keepers = set(reference_for(records, Cache(), sealed=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    files = {r.file_path: r.image_id for r in records if r.image_id in keepers}
    return copy_originals(files, request.destination)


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
    scopes: list[Collection]
    primary: bytes | None = None
    folders: list[FolderResult] = field(default_factory=list)
    reports: list[SummaryGroup] = field(default_factory=list)
    status: str = "pending"
    delivered: bool = False
    test_issue: TestIssue | None = None
    skip_comparisons: bool = False
    progress: TriageProgress | None = None
    error: str | None = None
    survivors: int = 0
    picks: list[ImageRecord] = field(default_factory=list)
    remaining: list[ImageRecord] = field(default_factory=list)
    ratings: dict[str, float] = field(default_factory=dict)
    keeper_ids: list[str] | None = None
    strongest_ids: set[str] | None = None
    other_edits: travel.OtherEdits | None = None
    keeper_report: KeeperReport | None = None
    primary_ranking: str = ""
    saved_rankings: list[ComparisonRow] = field(default_factory=list)
    saved_keeper_ranks: dict[str, dict[str, int]] = field(default_factory=dict)
    combined_at_30: CombinedShortlists | None = None
    comparison_notes: list[str] = field(default_factory=list)
    unscored: list[ImageRecord] = field(default_factory=list)
    alternatives: dict[str, list[ImageRecord]] = field(default_factory=dict)
    comparison_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def record_exposure(self) -> TestIssue | None:
        # If all reviews failed, an ordinary result just identifies the files
        # to check. There is no ranking to influence a future blind review.
        if not self.picks and not self.keeper_ids:
            return None
        return Cache().record_ranking(
            collection_id(self.records),
            self.keeper_ids,
            image_ids=(r.image_id for r in self.records),
            primary_hash=self.primary,
        )

    def test_snapshot(self, job_id: str) -> DeliveredTest | None:
        if not self.reports or self.primary is None:
            return None
        return DeliveredTest(
            job_id=job_id,
            collection=collection_id(self.records),
            primary=self.primary.hex(),
            reports=self.reports,
            mode=self.config.mode,
            criteria=self.config.criteria,
            grouped=self.config.group_similar,
            per_folder=self.config.per_folder,
            blind=self.config.check_blind,
            issue=self.test_issue,
        )

    def advance(self, phase: str, done: int, total: int, message: str) -> None:
        percentage = done * 100 / total
        if not self.config.on_device and self.config.passes == 2:
            percentage = percentage / 2 + (50 if phase == "fine" else 0)
        elif self.config.group_similar:
            percentage = percentage / 2 + (50 if phase == "grouping" else 0)
        self.progress = TriageProgress(
            phase=phase,
            current_step=done,
            total_steps=total,
            percentage=percentage,
            message=message,
        )


_triage_jobs: dict[str, Job] = {}
_starting: asyncio.Event | None = None


@router.get("/active")
async def active_triage(resume: str | None = None):
    """Reconnect to a running job without creating work or revealing its order."""
    # A reload can beat the original request's scan of the source and keepers.
    # Defer restoring the library until we know if a job was registered.
    while _starting is not None:
        await _starting.wait()
    for job_id, job in _triage_jobs.items():
        if job.status in ("pending", "processing") or (
            job.status == "completed" and (not job.delivered or resume == job_id)
        ):
            return {
                "job_id": job_id,
                "photo_count": len(job.records),
                "config": job.config,
                "keeper_count": len(job.keeper_ids or []),
                "collection_id": collection_id(job.records),
            }
    return None


def _get_job(job_id: str, completed: bool = False) -> Job:
    job = _triage_jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Triage job not found")
    if completed and job.status != "completed":
        raise HTTPException(400, "Triage not complete")
    return job


@router.post("/start", response_model=TriageStartResponse)
async def start_triage(config: TriageConfig, background_tasks: BackgroundTasks):
    global _starting
    if _starting is not None or any(
        job.status in ("pending", "processing") for job in _triage_jobs.values()
    ):
        raise HTTPException(409, "Triage is already running")
    ready = _starting = asyncio.Event()
    try:
        return await _prepare_triage(config, background_tasks)
    finally:
        _starting = None
        ready.set()


async def _prepare_triage(config: TriageConfig, background_tasks: BackgroundTasks):
    directory = Path(config.directory)
    if (config.mode == "library") != (config.library is not None):
        raise HTTPException(400, "Library scores require the scored folder.")
    if config.compare_library and (not config.on_device or config.library):
        raise HTTPException(400, "Compare the library with another offline method.")
    if config.keeper_folder_id is not None and config.keeper_folder is None:
        raise HTTPException(400, "Select a keeper folder for this comparison.")
    if config.other_edits_id is not None and not (
        config.per_folder and config.layout_id and config.keeper_folder_id
    ):
        raise HTTPException(400, "Load the travel test with all three AI edits first.")
    if config.blind_collection_id is not None and not config.check_blind:
        raise HTTPException(400, "A sealed collection requires a blind check.")
    checking = config.keeper_folder is not None or config.check_blind
    extra = config.include_builtins or config.include_curator or config.include_qwen
    if config.saved_only and (not config.on_device or extra):
        raise HTTPException(
            400,
            "Use saved reviews with an offline ranking and no extra comparisons.",
        )
    if extra and not checking:
        raise HTTPException(400, "Choose your keepers before comparing rankings.")
    if config.layout_id is not None and not config.per_folder:
        raise HTTPException(400, "A folder layout requires per-folder shortlists.")
    if config.per_folder and not config.on_device:
        raise HTTPException(400, "Per-folder shortlists require an offline mode.")
    if not config.on_device and (config.group_similar or checking):
        raise HTTPException(400, "Grouping and keeper checks require a local mode.")
    if config.mode == "account" and not get_auth_token():
        raise HTTPException(401, "Log in for account triage or choose local estimates.")
    if config.mode == "openrouter" and not os.getenv("OPENROUTER_API_KEY"):
        raise HTTPException(
            400, "Add an OpenRouter key in Settings or choose local estimates."
        )

    if config.library:
        config.criteria = library_name(config.library.backend, config.library.weight)
    elif config.mode in KEEPER_MODES:
        if "criteria" in config.model_fields_set and config.criteria != "keepers":
            raise HTTPException(400, "This model ranks for keepers.")
        config.criteria = "keepers"
    elif config.on_device and config.criteria not in CRITERIA:
        raise HTTPException(400, "Choose Standout, Technical Quality or Portfolio.")
    if config.keeper_folder is not None:
        try:
            check_separate_folders(directory, config.keeper_folder)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    records = await asyncio.to_thread(
        _records,
        directory,
        strict=checking or config.library is not None,
        per_folder=config.per_folder,
    )
    if config.library:
        await asyncio.to_thread(config.library.validate_scores, records)
    if config.per_folder:
        stamp = layout_id(records)
        if config.layout_id is not None and config.layout_id != stamp:
            raise HTTPException(
                409, "The folder layout changed. Check the split again."
            )
        config.layout_id = stamp
    if (
        config.blind_collection_id is not None
        and collection_id(records) != config.blind_collection_id
    ):
        raise HTTPException(409, "The folder changed. Reopen the blind review.")
    try:
        scopes = collections(records, config.target, per_folder=config.per_folder)
        target = sum(scope.target for scope in scopes)
        if not target and not checking:
            raise ValueError("No folder has a review slot. Choose a larger target.")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    keepers = None
    strongest = None
    other_edits = None
    if checking:
        try:
            keepers = await asyncio.to_thread(
                reference_for,
                records,
                Cache(),
                folder=config.keeper_folder,
                sealed=config.check_blind,
            )
            if config.keeper_folder is not None and keepers:
                strongest = await asyncio.to_thread(
                    read_strongest, config.keeper_folder, records, keepers
                )
                if config.other_edits_id is not None:
                    travel.validate_trips(records, keepers, strongest=strongest)
                    other_edits = await asyncio.to_thread(
                        travel.OtherEdits.load, directory, config.keeper_folder, records
                    )
                    if other_edits.identity != config.other_edits_id:
                        raise HTTPException(
                            409, "The AI edits changed. Reload the travel test."
                        )
        except (OSError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc
    if config.keeper_folder is not None and keepers is not None:
        stamp = _folder_id(records, keepers, strongest)
        if config.keeper_folder_id is not None and config.keeper_folder_id != stamp:
            raise HTTPException(
                409,
                "The photos or keeper choices changed. Choose the keeper folder again.",
            )
        config.keeper_folder_id = stamp
    grids = 0
    if not config.on_device:
        grids = math.ceil(len(records) / 400)
        if config.passes == 2:
            grids += math.ceil(min(target * 2.5, len(records)) / 16)

    # Discard previous results only after a new scan succeeds.
    _triage_jobs.clear()
    job_id = str(uuid.uuid4())
    job = Job(
        config,
        records,
        target,
        scopes,
        keeper_ids=keepers,
        strongest_ids=strongest,
        other_edits=other_edits,
    )
    _triage_jobs[job_id] = job
    background_tasks.add_task(run_triage_background, job)
    return TriageStartResponse(
        job_id=job_id,
        status="processing",
        photo_count=len(records),
        estimated_grids=grids,
    )


async def _rank_local(job: Job) -> list[ImageRecord]:
    extra = comparison_methods(
        job.config.library.backend if job.config.library else job.config.mode,
        include_builtins=job.config.include_builtins,
        include_curator=job.config.include_curator,
        include_qwen=job.config.include_qwen,
    )
    size = len(job.records)
    uses_scenes = job.config.mode in SCENE_MODES
    uses_qwen_vision = job.config.mode in QWEN_VISION_MODES
    primary_passes = 1 + int(uses_qwen_vision) + int(uses_scenes)

    def progress(i: int, total: int, stage: int = 0) -> None:
        step = i
        if stage:
            label = f"Comparing {extra[stage - 1]}"
            step += (primary_passes + stage - 1) * size
        elif uses_qwen_vision:
            label = f"{VISUAL_PASS_NAMES[i // size]} · photo"
            i, total = i % size, size
        else:
            label = "Scoring photo"
        job.advance(
            "comparison" if stage else "local",
            step,
            (primary_passes + len(extra)) * size,
            f"{label} {i + 1} of {total}",
        )

    def cancelled() -> bool:
        return job.status == "cancelled"

    cache = Cache()
    alternatives: dict[str, str] = {}
    if job.config.library:
        ratings = job.config.library.scores.copy()
    elif job.config.mode in KEEPER_MODES:
        if uses_qwen_vision and not job.config.saved_only:
            await asyncio.to_thread(
                check_visual_cache,
                job.records,
                cache,
                has_siglip=siglip.status().state == "ready",
                has_qwen=qwen_vision.status().state == "ready",
                has_scene_models=not uses_scenes
                or scene_models.status().state == "ready",
                joint=job.config.mode == "apple-five",
                per_folder=job.config.per_folder,
                cancelled=cancelled,
            )
            if cancelled():
                return []
        ratings, _ = await asyncio.to_thread(
            keeper_ratings,
            job.records,
            cache,
            curator.assess,
            assess_siglip=siglip.assess,
            assess_qwen_vision=qwen_vision.assess,
            assess_scene_models=scene_models.assess,
            assess_scene_stages=scene_models.assess_with_stages,
            mode=job.config.mode,
            saved_only=job.config.saved_only,
            per_folder=job.config.per_folder,
            alternatives=alternatives,
            progress=progress,
            cancelled=cancelled,
        )
    elif job.config.saved_only:
        reviews = await asyncio.to_thread(
            cached_reviews,
            job.records,
            cache,
            QwenLocalClient if job.config.mode == "local" else QuickClient,
            required=True,
        )
        ratings = ratings_from_reviews(reviews, job.config.criteria)
    else:
        client = local_ai if job.config.mode == "local" else QuickClient()
        pipeline = ScoringPipeline(get_default_config(), cache, client)
        ratings = await asyncio.to_thread(
            review_ratings,
            job.records,
            pipeline,
            job.config.criteria,
            progress=progress,
            cancelled=cancelled,
            note=job.comparison_notes.append,
        )

    if cancelled():
        return []
    job.survivors = len(ratings)
    for stage, method in enumerate(extra, 1):
        if cancelled():
            return []
        if job.skip_comparisons:
            break
        try:
            skipped = await asyncio.to_thread(
                score_comparison,
                method,
                job.records,
                cache,
                assess_curator=curator.assess,
                qwen=local_ai,
                progress=lambda i, total, n=stage: progress(i, total, n),
                cancelled=lambda: cancelled() or job.skip_comparisons,
            )
        except LocalInferenceError:
            # A secondary model failing must not invalidate the primary order.
            job.comparison_notes.append(
                f"{method} unavailable. Check the model and retry."
            )
        else:
            if skipped and not job.skip_comparisons:
                job.comparison_notes.append(
                    f"{method} incomplete. Missing {skipped} of {len(job.records)} reviews."
                )
    job.advance("ranking", 1, 1, "Ordering photos…")
    if job.skip_comparisons:
        job.comparison_notes.append(
            "You stopped extra comparisons. Run the same test to reuse saved reviews and finish."
        )
    shortlists = await asyncio.to_thread(
        rank_collections,
        job.scopes,
        ratings,
        cache,
        group_similar=job.config.group_similar,
        progress=lambda i, total: job.advance(
            "grouping", i, total, f"Comparing similar photos · {i + 1} of {total}"
        ),
        cancelled=cancelled,
    )
    if cancelled():
        return []
    job.primary = trial_hash(
        shortlists, job.config.mode, job.config.criteria, job.config.group_similar
    )
    # A travel edit has an order, but no meaningful standalone score.
    if job.config.mode not in TRAVEL_MODES:
        job.ratings = ratings
    job.unscored = [r for r in job.records if r.image_id not in ratings]
    picks = [photo for row in shortlists for photo in row.picks]
    job.remaining = [
        photo for row in shortlists for photo in row.ranking.ordered[row.scope.target :]
    ]
    shown = {r.image_id for r in picks}
    reference = set(job.keeper_ids or [])
    if reference:
        job.primary_ranking = ranking_name(job.config.mode, job.config.criteria)
    for row in shortlists:
        if cancelled():
            return []
        for group in row.ranking.groups:
            if group[0] in shown:
                for key in group[1:]:
                    alternatives[key] = group[0]
        summary = FolderResult(
            name=row.scope.name,
            image_ids=[r.image_id for r in row.scope.records],
            target=row.scope.target,
        )
        if reference:
            report = row.evaluate(
                reference, strongest=job.strongest_ids, other_edits=job.other_edits
            )
            job.reports.append(
                SummaryGroup(
                    target=row.scope.target,
                    eligible=[
                        r.image_id for r in row.scope.records if r.image_id not in shown
                    ],
                    report=report,
                )
            )
            if report.keeper_count:
                summary.keeper_report = report
        if summary.keeper_report:
            # A reload must preserve these exact ranks even if the cache changes.
            (
                summary.saved_rankings,
                summary.saved_keeper_ranks,
                summary.combined_at_30,
            ) = await asyncio.to_thread(
                comparison_details,
                row.scope.records,
                row.scope.keepers(reference),
                cache,
                group_similar=job.config.group_similar,
                primary_order=(
                    job.primary_ranking,
                    [r.image_id for r in row.ranking.ordered],
                ),
                library_snapshot=job.config.library is not None,
            )
        if job.config.per_folder:
            job.folders.append(summary)
        else:
            job.keeper_report = summary.keeper_report
            job.saved_rankings = summary.saved_rankings
            job.saved_keeper_ranks = summary.saved_keeper_ranks
            job.combined_at_30 = summary.combined_at_30
    # Expose only direct alternatives of visible picks. Opening these extra
    # frames is counted separately and cannot improve the original test.
    for photo in job.remaining:
        winner = alternatives.get(photo.image_id)
        if winner in shown:
            job.alternatives.setdefault(winner, []).append(photo)
    return picks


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
            if not picks and not job.unscored and job.target:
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


@router.post("/{job_id}/skip-comparisons")
async def skip_comparisons(job_id: str):
    """Finish the primary shortlist after the current optional review."""
    job = _get_job(job_id)
    if not job.config.on_device or not job.keeper_ids:
        raise HTTPException(400, "Only offline keeper tests have extra comparisons.")
    if job.status == "completed" or (
        job.progress and job.progress.phase in ("ranking", "grouping")
    ):
        # The last comparison finished before the button press arrived.
        return {"skipped": False}
    if (
        job.status != "processing"
        or job.progress is None
        or job.progress.phase != "comparison"
    ):
        raise HTTPException(409, "Wait for the main ranking to finish.")
    job.skip_comparisons = True
    return {"skipped": True}


@router.get("/{job_id}/status", response_model=TriageStatusResponse)
def get_triage_status(job_id: str):
    job = _get_job(job_id)
    progress = job.progress if job.status == "processing" else None
    if progress and progress.phase == "comparison" and job.skip_comparisons:
        progress = progress.model_copy(
            update={"phase": "finishing", "message": "Finishing the current photo…"}
        )
    return TriageStatusResponse(
        job_id=job_id,
        status=job.status,
        progress=progress,
        total_input=len(job.records),
        pass1_survivors=job.survivors,
        final_selected=len(job.picks),
        error_message=job.error,
    )


def _checked_job(job: Job) -> Job:
    """Keep the original order and decisions when only file paths have changed."""
    try:
        for record in job.records:
            record.require_current()
        return job
    except PhotoChangedError as changed:
        try:
            current = discover_images(Path(job.config.directory), strict=True)
        except (OSError, ValueError) as exc:
            raise changed from exc
        by_name = {r.relative_path: r for r in current}
        try:
            fresh = unique_photos(current, separate_folders=job.config.per_folder)
        except ValueError as exc:
            raise changed from exc
        if job.config.per_folder and (
            not fresh or layout_id(fresh) != job.config.layout_id
        ):
            raise
        by_id = {r.image_id: r for r in fresh}
        if by_id.keys() != {r.image_id for r in job.records}:
            raise
        # A new duplicate can sort before an existing representative. Preserve
        # that representative, and never accept replacement bytes at its path.
        for old in job.records:
            if same_path := by_name.get(old.relative_path):
                if same_path.image_id != old.image_id:
                    raise
                by_id[old.image_id] = same_path

    def refresh(rows: list[ImageRecord]) -> list[ImageRecord]:
        return [by_id[r.image_id] for r in rows]

    return replace(
        job,
        records=refresh(job.records),
        folders=[
            folder.model_copy(
                update={
                    "name": str(Path(by_id[folder.image_ids[0]].relative_path).parent)
                }
            )
            for folder in job.folders
        ],
        picks=refresh(job.picks),
        remaining=refresh(job.remaining),
        unscored=refresh(job.unscored),
        alternatives={key: refresh(group) for key, group in job.alternatives.items()},
    )


async def _review_job(job_id: str) -> Job:
    job = _get_job(job_id, completed=True)
    checked = await asyncio.to_thread(_checked_job, job)
    # A cancel, new start or another reload can finish while rehashing.
    current = _get_job(job_id, completed=True)
    if current is job:
        _triage_jobs[job_id] = checked
        return checked
    return current


def _result_photos(job: Job, thumbnails: bool) -> list[TriagePhoto]:
    """Prepare any requested previews off the event loop."""
    photos = []
    preview_size = 640 if len(job.picks) <= 3 else 240
    for index, record in enumerate(job.picks + job.remaining):
        thumbnail = None
        # The offline continuation preserves the original ranking. Send
        # metadata only until the reviewer asks to see more pictures.
        if thumbnails and index < len(job.picks):
            try:
                with display_image(record.file_path, preview_size) as image:
                    thumbnail, _ = encode_image_base64(image, 80)
            except (OSError, ValueError, Image.DecompressionBombError):
                pass
            record.require_current()
        photos.append(
            TriagePhoto(
                image_id=record.image_id,
                file_path=str(record.file_path),
                relative_path=record.relative_path,
                filename=record.filename,
                thumbnail=thumbnail,
                rating=job.ratings.get(record.image_id),
            )
        )
    return photos


@router.get("/{job_id}/results", response_model=TriageResultsResponse)
async def get_triage_results(job_id: str, thumbnails: bool = True):
    job = await _review_job(job_id)
    photos = await asyncio.to_thread(_result_photos, job, thumbnails)
    # Cancel and start also run on this loop. Recheck after the file work
    # and publish without yielding, so a deleted job cannot taint a blind test.
    _get_job(job_id, completed=True)
    reports = (
        [job.keeper_report]
        if not job.folders
        else [row.keeper_report for row in job.folders]
    )
    missed = [key for report in reports if report for key in report.missed_ids]
    records = {r.image_id: r for r in job.records}
    if not job.delivered:
        job.test_issue = job.record_exposure()
    snapshot = job.test_snapshot(job_id)
    cutoff = len(job.picks)
    results = TriageResultsResponse(
        job_id=job_id,
        status=job.status,
        selected_photos=photos[:cutoff],
        remaining_photos=photos[cutoff:],
        total_input=len(job.records),
        pass1_survivors=job.survivors,
        final_selected=cutoff,
        target=job.config.target,
        criteria=job.config.criteria,
        keeper_report=job.keeper_report,
        strongest_ids=sorted(job.strongest_ids or ()),
        folders=job.folders,
        reviewed_extras=snapshot.reviewed_extras() if snapshot else [],
        review_receipt=snapshot.receipt() if snapshot else None,
        primary_ranking=job.primary_ranking,
        saved_rankings=job.saved_rankings,
        saved_keeper_ranks=job.saved_keeper_ranks,
        combined_at_30=job.combined_at_30,
        comparison_notes=job.comparison_notes,
        exploratory=job.test_issue is not None,
        test_issue=job.test_issue,
        missed_keepers=[records[key] for key in missed],
        unscored_photos=job.unscored,
        alternatives=job.alternatives,
    )
    job.delivered = True
    return results


class ExtraReviewRequest(BaseModel):
    extras: set[str] = Field(max_length=2000)
    receipt: str | None = Field(default=None, max_length=5_000_000)


class SummaryRequest(ExtraReviewRequest):
    loaded: set[int] = Field(max_length=2000)
    failed: set[int] = Field(max_length=2000)


def _delivered_test(job_id: str, receipt: str | None) -> DeliveredTest:
    if not _triage_jobs and receipt:
        # A restarted engine may recover a report without reviving an old job.
        return DeliveredTest.restore(job_id, receipt)
    job = _get_job(job_id, completed=True)
    snapshot = job.test_snapshot(job_id)
    if not job.delivered or snapshot is None:
        raise HTTPException(400, "Open the completed keeper test first.")
    return snapshot


@router.post("/{job_id}/extras")
def review_extras(job_id: str, request: ExtraReviewRequest):
    """Reserve the review cost before showing frames outside the fixed list."""
    return _delivered_test(job_id, request.receipt).reviewed_extras(request.extras)


@router.post("/{job_id}/summary")
def export_summary(job_id: str, request: SummaryRequest):
    """Use the original test even if a model, cache, or file has since changed."""
    review = _delivered_test(job_id, request.receipt)
    if not (request.loaded | request.failed) <= set(range(len(review.reports))):
        raise HTTPException(400, "The review folders changed.")
    return {
        "text": keeper_summary(
            review.reports,
            mode=review.mode,
            criteria=review.criteria,
            grouped=review.grouped,
            per_folder=review.per_folder,
            blind=review.blind,
            issue=review.issue,
            extras=set(review.reviewed_extras(request.extras)),
            loaded=request.loaded,
            failed=request.failed,
        )
    }


@router.post("/{job_id}/similar-picks", response_model=list[tuple[str, str]])
async def similar_picks(job_id: str, folder: int | None = None):
    """Compare only previously delivered picks from one ranked collection."""
    job = _get_job(job_id, completed=True)
    if not job.delivered:
        raise HTTPException(409, "Open the completed shortlist first.")
    if job.config.mode not in repeats.RULES:
        raise HTTPException(
            400,
            "Select Apple Vision, Scene coverage or Five together to compare picks.",
        )
    if job.config.per_folder:
        if folder is None or not 0 <= folder < len(job.folders):
            raise HTTPException(400, "Select a folder by its zero-based index.")
    elif folder is not None:
        raise HTTPException(400, "This shortlist has a single review budget.")

    async with job.comparison_lock:
        checked = await _review_job(job_id)
        picks = checked.picks
        if folder is not None:
            ids = set(checked.folders[folder].image_ids)
            picks = [photo for photo in picks if photo.image_id in ids]

        def compare() -> list[tuple[str, str]]:
            return repeats.compare_picks(
                picks,
                Cache(),
                mode=checked.config.mode,
                saved_only=checked.config.saved_only,
            )

        try:
            pairs = await asyncio.to_thread(compare)
        except LocalInferenceError as exc:
            raise HTTPException(409, str(exc)) from exc
        _get_job(job_id, completed=True)  # A new triage may have superseded this one.
        return pairs


@router.get("/{job_id}/comparison", response_model=list[ComparisonRow])
async def compare_triage(job_id: str, folder: int | None = None):
    """Only show aggregate comparisons after a completed, requested keeper test."""
    job = await _review_job(job_id)
    if job.folders and job.keeper_ids:
        if folder is None or not 0 <= folder < len(job.folders):
            raise HTTPException(400, "Select a folder by its zero-based index.")
        job.record_exposure()
        return job.folders[folder].saved_rankings
    if not job.keeper_ids or not job.keeper_report:
        raise HTTPException(400, "Run a keeper test first.")
    if job.saved_rankings:
        job.record_exposure()
    return job.saved_rankings


@router.delete("/{job_id}")
async def cancel_triage(job_id: str):
    job = _get_job(job_id)
    job.status = "cancelled"
    del _triage_jobs[job_id]
    return {"message": "Triage job cancelled"}


def _check_destination(directory: Path, keepers: Path, destination: Path) -> None:
    """Protect the other travel edits, including after the engine restarts."""
    try:
        check_separate_folders(directory, keepers, destination)
        if (
            directory.name == "Photos"
            and directory.parent == keepers.parent
            and keepers.name in travel.EDIT_FOLDERS.values()
        ):
            for name in travel.EDIT_FOLDERS.values():
                folder = directory.parent / name
                if folder.is_dir():
                    check_separate_folders(directory, folder, destination)
            if contains_directory(directory, destination):
                raise ValueError("Choose a destination outside the travel test photos.")
    except (OSError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/{job_id}/copy-reviewed")
def copy_reviewed(job_id: str, request: CopyRequest):
    """Resolve explicit choices against discovery, including CLI shortlist links."""
    job = _triage_jobs.get(job_id)
    if job is not None:
        if not job.delivered or Path(job.config.directory) != request.directory:
            raise HTTPException(409, "Open the completed shortlist before copying.")
        records = job.records
        keepers = job.config.keeper_folder
    else:
        # A restarted engine has no job. Never join arbitrary request paths
        # onto the root or follow directory links the scanner skipped.
        # Match the checked paths before deduplication. A newer duplicate
        # sorting before a checked original must not change its filename.
        records = discover_images(
            request.directory, relative_paths=set(request.selected)
        )
        keepers = request.keeper_folder
    if keepers is not None:
        _check_destination(request.directory, keepers, request.destination)
    files = {
        r.file_path: r.image_id
        for r in records
        if request.selected.get(r.relative_path) == r.image_id
    }
    if not files or len(files) != len(request.selected):
        raise HTTPException(409, "The selection changed. Reopen the folder.")
    # Verify the bytes again while copying, even when reusing live records.
    return copy_originals(files, request.destination)


@router.post("/{job_id}/copy-selected")
def copy_selected_photos(
    job_id: str, destination: str, selected_ids: list[str] | None = None
):
    """Only copy checked results. Never overwrite an original or follow a destination link."""
    job = _get_job(job_id, completed=True)
    if job.config.keeper_folder is not None:
        _check_destination(
            Path(job.config.directory), job.config.keeper_folder, Path(destination)
        )
    wanted = (
        set(selected_ids)
        if selected_ids is not None
        else {p.image_id for p in job.picks}
    )
    # Local results can also open lower-ranked and skipped files. The grid
    # providers return only picks and have no ranked continuation.
    available = {r.image_id for r in job.picks + job.remaining + job.unscored}
    files = {
        r.file_path: r.image_id
        for r in job.records
        if r.image_id in wanted and r.image_id in available
    }

    # A direct client can export the automatic picks without fetching results.
    # Even a partial export has then revealed part of the shortlist.
    def record_first_copy() -> None:
        job.record_exposure()

    return copy_originals(files, Path(destination), on_first_copy=record_first_copy)
