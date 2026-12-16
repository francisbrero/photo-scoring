"""Photo discovery and thumbnail handlers."""

from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel
from PIL import Image

from photo_score.inference.image_utils import (
    encode_image_base64,
    load_and_preprocess_image,
)
from photo_score.ingestion.discover import discover_images, compute_image_id
from photo_score.ingestion.metadata import extract_exif

from .copying import copy_originals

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


class CopyRequest(BaseModel):
    directory: Path
    destination: Path
    selected: dict[str, str]  # relative path to the content hash at review time


@router.post("/copy")
def copy_favorites(request: CopyRequest):
    """Only copy reviewed originals inside the selected folder."""
    root = request.directory.resolve()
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
    exif: Optional[dict]
    file_size: int
    dimensions: Optional[tuple[int, int]]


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
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def _preview(path: str, size: int, quality: int) -> ThumbnailResponse:
    """Share orientation, resizing and JPEG handling with the scoring pipeline."""
    image_path = Path(path)
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail=f"Image not found: {path}")
    try:
        with load_and_preprocess_image(image_path, size) as image:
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
def preview_image(path: str, size: int = Query(480, ge=1, le=2400)):
    """Serve a lazy-loading JPEG without embedding the original's metadata."""
    image_path = Path(path)
    if not image_path.is_file():
        raise HTTPException(404, "Image not found")
    try:
        with _preview_slots, load_and_preprocess_image(image_path, size) as image:
            data = BytesIO()
            image.save(data, format="JPEG", quality=90 if size > 600 else 82)
            return Response(
                data.getvalue(),
                media_type="image/jpeg",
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
        dimensions = None
        try:
            with Image.open(file_path) as img:
                dimensions = (img.width, img.height)
        except Exception:
            pass

        return MetadataResponse(
            image_id=image_id,
            exif=exif,
            file_size=file_size,
            dimensions=dimensions,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get metadata: {e}")
