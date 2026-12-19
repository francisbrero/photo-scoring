"""Photo discovery and thumbnail handlers."""

from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException, Query, Response
from PIL import Image
from pydantic import BaseModel

from photo_score.inference.image_utils import encode_image_base64, prepare_preview
from photo_score.ingestion.discover import (
    compute_image_id,
    discover_images,
    image_record,
)
from photo_score.ingestion.metadata import extract_exif
from photo_score.triage.reference import check_separate_folders

from .copying import CopyRequest, copy_originals

router = APIRouter()
# Limit full-resolution image decoding even on very large contact sheets.
_preview_slots = BoundedSemaphore(3)


class ImageRecord(BaseModel):
    """Image record with metadata."""

    image_id: str
    file_path: str
    filename: str
    relative_path: str


class DiscoverResponse(BaseModel):
    """Response for image discovery."""

    images: list[ImageRecord]
    total: int


@router.post("/copy")
def copy_favorites(request: CopyRequest):
    """Only copy reviewed originals inside the selected folder."""
    root = request.directory.resolve()
    if request.keeper_folder is not None:
        try:
            check_separate_folders(root, request.keeper_folder, request.destination)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    files = {}
    for relative, image_id in request.selected.items():
        src = root / relative
        if Path(relative).is_absolute() or not src.resolve().is_relative_to(root):
            raise HTTPException(400, "Choose photos inside the open folder")
        files[src] = image_id
    return copy_originals(files, request.destination)


class ThumbnailResponse(BaseModel):
    """Response for thumbnail generation."""

    image_id: str
    data: str  # base64 encoded
    width: int
    height: int
    format: str


class MetadataResponse(BaseModel):
    """Response for image metadata."""

    image_id: str
    exif: dict | None
    file_size: int
    dimensions: tuple[int, int] | None


@router.get("/discover", response_model=DiscoverResponse)
def discover(
    directory: str = Query(..., description="Directory path to scan for images"),
):
    """Discover images in a directory."""
    dir_path = Path(directory)

    if not dir_path.exists():
        raise HTTPException(status_code=404, detail=f"Directory not found: {directory}")

    if not dir_path.is_dir():
        raise HTTPException(
            status_code=400, detail=f"Path is not a directory: {directory}"
        )

    try:
        records = discover_images(dir_path)
        images = [
            ImageRecord(
                image_id=r.image_id,
                file_path=str(r.file_path),
                filename=r.filename,
                relative_path=r.relative_path,
            )
            for r in records
        ]
        return DiscoverResponse(images=images, total=len(images))
    except OSError as e:
        raise HTTPException(status_code=500, detail=str(e))


@contextmanager
def display_image(path: Path, size: int | None = None) -> Iterator[Image.Image]:
    """Limit preview decoding to the displayed size. Omit size for pixel crops."""
    with _preview_slots, Image.open(path) as source:
        # Some cameras store a multi-picture JPEG under a .JPG extension. Its
        # primary image supports the same scaled decoder as a regular JPEG.
        if size is not None and source.format in ("JPEG", "MPO"):
            source.draft("RGB", (size, size))
        with prepare_preview(source) as image:
            if size is not None:
                image.thumbnail((size, size), Image.Resampling.LANCZOS)
            yield image


def _preview(path: str, size: int, quality: int) -> ThumbnailResponse:
    """Return a resized, oriented JPEG."""
    image_path = Path(path)
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail=f"Image not found: {path}")
    try:
        with display_image(image_path, size) as image:
            data, _ = encode_image_base64(image, quality)
            return ThumbnailResponse(
                image_id=compute_image_id(image_path),
                data=data,
                width=image.width,
                height=image.height,
                format="jpeg",
            )
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=422, detail="Unable to decode photo") from exc


@router.get("/thumbnail", response_model=ThumbnailResponse)
def get_thumbnail(path: str, size: int = Query(300, ge=1, le=2048)):
    return _preview(path, size, 85)


@router.get("/preview")
def preview_image(
    path: str,
    size: int = Query(480, ge=1, le=2400),
    image_id: str | None = None,
):
    """Serve a lazy-loading JPEG without embedding the original's metadata."""
    return _photo_response(path, image_id, size, size)


@router.get("/detail")
def photo_detail(
    path: str,
    image_id: str = Query(..., min_length=64, max_length=64),
    x: float = Query(..., ge=0, le=1),
    y: float = Query(..., ge=0, le=1),
    width: int = Query(..., ge=1, le=2400),
    height: int = Query(..., ge=1, le=2400),
):
    """Return original pixels around a normalized point in the upright image."""
    return _photo_response(path, image_id, width, height, (x, y))


def _photo_response(
    path: str,
    image_id: str | None,
    width: int,
    height: int,
    focus: tuple[float, float] | None = None,
) -> Response:
    image_path = Path(path)
    if not image_path.is_file():
        raise HTTPException(404, "Image not found")
    try:
        expected = image_record(image_path, image_path.name) if image_id else None
        if expected and expected.image_id != image_id:
            raise HTTPException(409, "The photo changed. Refresh the folder.")
        data = BytesIO()
        with display_image(image_path, width if focus is None else None) as image:
            if focus is None:
                image.save(data, format="JPEG", quality=90 if width > 600 else 82)
            else:
                width = min(width, image.width)
                height = min(height, image.height)
                x = round(focus[0] * image.width - width / 2)
                y = round(focus[1] * image.height - height / 2)
                x = max(0, min(x, image.width - width))
                y = max(0, min(y, image.height - height))
                with image.crop((x, y, x + width, y + height)) as detail:
                    detail.info.clear()
                    detail.save(data, format="PNG", compress_level=1)
        if expected:
            expected.require_current()
        return Response(
            data.getvalue(),
            media_type="image/jpeg" if focus is None else "image/png",
            headers={"Cache-Control": "no-store"},
        )
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Unable to decode photo") from exc


@router.get("/full", response_model=ThumbnailResponse)
def get_full_image(path: str, max_size: int = Query(2000, ge=1, le=8192)):
    return _preview(path, max_size, 92)


@router.get("/metadata", response_model=MetadataResponse)
def get_metadata(
    path: str = Query(..., description="Path to the image file"),
):
    """Get metadata for an image."""
    file_path = Path(path)

    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Image not found: {path}")

    try:
        image_id = compute_image_id(file_path)
        exif = extract_exif(file_path)
        file_size = file_path.stat().st_size

        # Get dimensions
        try:
            with Image.open(file_path) as img:
                dimensions = img.size
        except (OSError, ValueError, Image.DecompressionBombError):
            dimensions = None

        return MetadataResponse(
            image_id=image_id,
            exif=exif,
            file_size=file_size,
            dimensions=dimensions,
        )
    except OSError as e:
        raise HTTPException(status_code=500, detail=f"Failed to get metadata: {e}")
