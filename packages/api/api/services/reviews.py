"""Share one hosted review across the web, desktop and metadata routes."""

import asyncio
import logging
from dataclasses import dataclass
from uuid import uuid4

from fastapi import HTTPException
from supabase import Client

from .openrouter import (
    MODEL_REVISION,
    MODEL_SCORING,
    InferenceError,
    OpenRouterService,
    Review,
)
from .scoring import compute_scores

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AccountReview:
    image_hash: str
    attributes: dict
    features: dict
    metadata: dict
    critique: dict
    balance: int
    cached: bool

    @property
    def scores(self) -> dict:
        return compute_scores(self.attributes)


def decode_preview(encoded: str) -> bytes:
    try:
        return OpenRouterService.decode_base64_image(encoded)
    except (ValueError, IndexError) as exc:
        raise HTTPException(400, "Invalid base64 image data") from exc


def _cache_payload(review: Review, image_hash: str) -> dict:
    critique = review.critique.model_dump()
    tips = list(review.critique.could_improve)
    if review.critique.key_recommendation:
        tips.append(review.critique.key_recommendation)
    return {
        "attributes": {
            **review.attributes.model_dump(),
            "image_id": image_hash,
            "model_name": MODEL_SCORING,
            "model_version": MODEL_REVISION,
        },
        "features": review.features,
        "metadata": review.metadata.model_dump(),
        "critique": {
            "description": review.metadata.description,
            "explanation": OpenRouterService.format_explanation(critique),
            "improvements": tips,
            "formatted_improvements": OpenRouterService.format_improvements(critique),
        },
    }


async def review_image(
    db: Client,
    user_id: str,
    image: bytes,
    image_hash: str | None = None,
    *,
    metadata_only: bool = False,
    prepaid: bool = False,
) -> AccountReview:
    """Claim a cache miss, then commit a complete review and its debit atomically."""
    digest = image_hash or OpenRouterService.compute_image_hash(image)
    if len(digest) > 64 or not digest.strip():
        raise HTTPException(400, "Invalid image hash")
    request_id = str(uuid4())

    async def exchange(payload: dict | None = None) -> dict:
        query = db.rpc(
            "photo_review",
            {
                "p_user_id": user_id,
                "p_image_hash": digest,
                "p_request_id": request_id,
                "p_metadata_only": metadata_only,
                "p_prepaid": prepaid,
                "p_result": payload,
            },
        )
        return (await asyncio.to_thread(query.execute)).data

    result = await exchange()
    if result["state"] == "claimed":
        try:
            response = await OpenRouterService().review(image)
            result = await exchange(_cache_payload(response, digest))
        except InferenceError as exc:
            raise HTTPException(503 if exc.retryable else 500, exc.message) from exc
        finally:
            # A failed model or database request must not block an immediate retry.
            # The request ID keeps a late cleanup from releasing another worker's claim.
            if result["state"] == "claimed":
                try:
                    release = (
                        db.table("photo_review_claims")
                        .delete()
                        .eq("user_id", user_id)
                        .eq("image_hash", digest)
                        .eq("request_id", request_id)
                    )
                    await asyncio.to_thread(release.execute)
                except Exception:
                    logger.warning("Failed to release review claim. It will expire automatically.")

    state = result["state"]
    if state == "insufficient":
        raise HTTPException(402, "Insufficient credits for this review.")
    if state == "pending":
        raise HTTPException(409, "Your remaining credits are in use. Retry after scoring finishes.")
    if state in ("busy", "stale"):
        raise HTTPException(409, "Another review of this photo is in progress. Retry shortly.")
    if state not in ("saved", "cached"):
        raise HTTPException(503, "Unable to retrieve the review.")

    # Older or synced records can have attributes without a critique, or only
    # metadata. Never generate another paid review to fill optional fields.
    critique = result["critique"] or {}
    metadata = result["metadata"] or {}
    metadata["description"] = metadata.get("description") or critique.get("description") or ""
    return AccountReview(
        image_hash=digest,
        attributes=result["attributes"] or {},
        metadata=metadata,
        features=result["features"] or {},
        critique=critique,
        balance=result["balance"],
        cached=state == "cached",
    )
