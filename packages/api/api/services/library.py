"""Shared permanent photo storage and scoring for uploads and triage selections."""

import asyncio
import hashlib
import logging
import uuid
from io import BytesIO

from fastapi import HTTPException, status
from PIL import Image
from pydantic import BaseModel
from supabase import Client

from .images import prepare_preview
from .reviews import review_image
from .scoring import Attributes

MAX_FILE_SIZE = 50 * 1024 * 1024
IMAGE_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heic": "heic",
    "image/heif": "heif",
}


class UploadResponse(BaseModel):
    """Response after uploading a photo."""

    id: str
    storage_path: str
    message: str
    already_scored: bool = False


class ScoreResponse(BaseModel):
    """Response after scoring a photo."""

    id: str
    final_score: float | None
    aesthetic_score: float | None
    technical_score: float | None
    description: str | None
    credits_remaining: int
    cached: bool


def photo_urls(supabase: Client, rows: list[dict]) -> dict[str, str]:
    """Sign one page of owned storage paths in one call."""
    paths = [row["storage_path"] for row in rows if row.get("storage_path")]
    if not paths:
        return {}
    try:
        signed = supabase.storage.from_("photos").create_signed_urls(paths, expires_in=3600)
        return {
            item["path"]: item["signedURL"]
            for item in signed
            if not item.get("error") and item.get("signedURL")
        }
    except Exception:
        # Keep ratings available if Storage is temporarily unavailable.
        logging.getLogger(__name__).warning("Could not retrieve photo previews")
        return {}


def scene_columns(features: dict) -> dict[str, str | None]:
    return {
        key: features[key] if isinstance(features.get(key), str) else None
        for key in ("scene_type", "lighting", "subject_position")
    }


async def download_photo(supabase: Client, storage_path: str) -> bytes:
    try:
        bucket = supabase.storage.from_("photos")
        return await asyncio.to_thread(bucket.download, storage_path)
    except Exception as exc:
        raise HTTPException(502, "Could not download the photo from storage.") from exc


def save_library_photo(
    supabase: Client, user_id: str, content: bytes, filename: str
) -> tuple[UploadResponse, bytes]:
    """Return the record and the bytes it represents for immediate review.

    Use the actual format, including on files copied from temporary storage.
    Keep the same HEIF conversion and content hash in both upload flows.
    """
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(400, "File size exceeds 50MB limit.")
    try:
        with Image.open(BytesIO(content)) as source:
            if source.format == "HEIF":
                buffer = BytesIO()
                prepare_preview(source).save(buffer, format="JPEG", quality=90)
                content = buffer.getvalue()
                content_type = "image/jpeg"
            elif source.format in ("JPEG", "PNG", "WEBP"):
                content_type = Image.MIME[source.format]
                source.verify()
            else:
                raise HTTPException(400, "Use a JPEG, PNG, WebP or HEIF photo.")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "Could not read the image. Please try a different file.") from exc
    file_ext = IMAGE_EXTENSIONS[content_type]

    # Compute image hash for deduplication
    image_hash = hashlib.sha256(content).hexdigest()

    # Check if this image already exists for this user
    existing = (
        supabase.table("scored_photos")
        .select("id, storage_path, final_score")
        .eq("user_id", user_id)
        .eq("image_hash", image_hash)
        .execute()
    )

    if existing.data:
        # Return existing photo instead of creating duplicate
        existing_photo = existing.data[0]
        return UploadResponse(
            id=existing_photo["id"],
            storage_path=existing_photo["storage_path"],
            message="Photo already exists. Returning existing photo.",
            already_scored=existing_photo.get("final_score") is not None,
        ), content

    # Generate unique filename
    unique_id = str(uuid.uuid4())
    storage_path = f"{user_id}/{unique_id}.{file_ext}"

    # Upload to Supabase Storage
    try:
        supabase.storage.from_("photos").upload(
            storage_path,
            content,
            {"content-type": content_type},
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save the photo in storage.",
        ) from e

    # Create database record with image hash
    photo_id = unique_id
    try:
        supabase.table("scored_photos").insert(
            {
                "id": photo_id,
                "user_id": user_id,
                "storage_path": storage_path,
                "original_filename": filename,
                "image_hash": image_hash,
            }
        ).execute()
    except Exception as e:
        # Clean up storage on failure
        try:
            supabase.storage.from_("photos").remove([storage_path])
        except Exception:
            logging.getLogger(__name__).exception("Could not remove the failed upload")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save the photo in the library.",
        ) from e

    return UploadResponse(
        id=photo_id,
        storage_path=storage_path,
        message="Photo uploaded successfully. Use /photos/{id}/score to score it.",
    ), content


async def score_library_photo(
    supabase: Client, user_id: str, photo_id: str, image: bytes, *, prepaid: bool = False
) -> ScoreResponse:
    """Save a review using bytes from an owned photo or a fresh upload."""
    review = await review_image(supabase, user_id, image, prepaid=prepaid)
    scores = review.scores
    critique = review.critique
    metadata = review.metadata
    improvements = critique.get("formatted_improvements") or " | ".join(
        critique.get("improvements", [])
    )
    update = (
        supabase.table("scored_photos")
        .update(
            {
                **scores,
                "description": metadata["description"],
                "explanation": critique.get("explanation", ""),
                "improvements": improvements,
                "location_name": metadata.get("location_name"),
                "location_country": metadata.get("location_country"),
                "model_scores": Attributes.model_validate(review.attributes).model_dump(),
                "features_json": review.features,
                **scene_columns(review.features),
            }
        )
        .eq("id", photo_id)
        .eq("user_id", user_id)
    )
    # If saving the library row fails, the review is already cached for a free retry.
    if not (await asyncio.to_thread(update.execute)).data:
        raise HTTPException(404, "Photo no longer exists")
    return ScoreResponse(
        id=photo_id,
        **scores,
        description=metadata["description"],
        credits_remaining=review.balance,
        cached=review.cached,
    )
