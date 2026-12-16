"""Cloud API client for inference."""

import asyncio
import os
from pathlib import Path

import httpx
from PIL import Image

from photo_score.inference.image_utils import (
    encode_image_base64,
    load_and_preprocess_image,
)

CLOUD_API_URL = os.environ.get(
    "PHOTO_SCORE_API_URL", "https://photo-score-api.onrender.com"
)


class CloudInferenceError(Exception):
    """Raised when cloud inference fails."""

    def __init__(self, message: str, status_code: int = 500, retryable: bool = False):
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        super().__init__(message)


class InsufficientCreditsError(CloudInferenceError):
    """Raised when user has insufficient credits."""

    def __init__(self, message: str = "Insufficient credits. Please purchase more."):
        super().__init__(message, status_code=402, retryable=False)


class AuthenticationError(CloudInferenceError):
    """Raised when authentication fails."""

    def __init__(self, message: str = "Not authenticated. Please log in."):
        super().__init__(message, status_code=401, retryable=False)


def get_auth_token() -> str | None:
    """Get auth token from settings file."""
    from .auth import get_auth_token as _get_auth_token

    return _get_auth_token()


def _encode_preview(image_path: str) -> str:
    """Only hand a resized, re-encoded preview to the cloud service."""
    try:
        with load_and_preprocess_image(Path(image_path)) as image:
            encoded, _ = encode_image_base64(image)
            return encoded
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise CloudInferenceError("Unable to read this photo", status_code=422) from exc


async def score_image(image_path: str, image_hash: str) -> dict:
    """Score an image using the cloud API.

    Uses /api/inference/analyze for full scoring pipeline including
    attributes, features, critique, and metadata.

    Args:
        image_path: Path to the image file
        image_hash: SHA256 hash of the image

    Returns:
        Dictionary with full scoring results:
        - attributes (composition, subject_strength, etc.)
        - scores (final_score, aesthetic_score, technical_score)
        - critique (explanation, improvements, description)
        - credits_remaining, cached

    Raises:
        CloudInferenceError: If inference fails
        InsufficientCreditsError: If user has no credits
        AuthenticationError: If user is not authenticated
    """
    token = get_auth_token()
    if not token:
        raise AuthenticationError()

    image_base64 = await asyncio.to_thread(_encode_preview, image_path)

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{CLOUD_API_URL}/api/inference/analyze",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "image_data": image_base64,
                    "image_hash": image_hash,
                },
                timeout=180.0,  # Full pipeline can take a while
            )

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 401:
                raise AuthenticationError("Session expired. Please log in again.")
            elif response.status_code == 402:
                raise InsufficientCreditsError()
            elif response.status_code == 429:
                raise CloudInferenceError(
                    "Rate limit exceeded. Please try again later.",
                    status_code=429,
                    retryable=True,
                )
            else:
                try:
                    detail = response.json().get("detail", "Scoring failed")
                except (ValueError, AttributeError):
                    detail = response.text or "Scoring failed"
                raise CloudInferenceError(detail, status_code=response.status_code)

    except httpx.TimeoutException:
        raise CloudInferenceError(
            "Request timed out. Please try again.",
            status_code=504,
            retryable=True,
        )
    except httpx.RequestError as e:
        raise CloudInferenceError(
            f"Cannot connect to Photo Scorer service: {e!s}",
            status_code=503,
            retryable=True,
        )


# Keep old function name as alias for backwards compatibility
async def analyze_image(image_path: str, image_hash: str) -> dict:
    """Deprecated: Use score_image instead."""
    return await score_image(image_path, image_hash)


async def push_attributes(attributes: list[dict]) -> dict:
    """Push attribute records to cloud sync endpoint.

    Args:
        attributes: List of dicts with image_id, attributes, metadata?, scored_at?

    Returns:
        Response dict with synced count and conflicts.
    """
    token = get_auth_token()
    if not token:
        raise AuthenticationError()

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{CLOUD_API_URL}/api/sync/attributes",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={"attributes": attributes},
                timeout=120.0,
            )

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 401:
                raise AuthenticationError("Session expired. Please log in again.")
            elif response.status_code == 422:
                detail = response.json().get("detail", "Validation error")
                raise CloudInferenceError(str(detail), status_code=422)
            else:
                detail = response.json().get("detail", "Push failed")
                raise CloudInferenceError(str(detail), status_code=response.status_code)

    except httpx.TimeoutException:
        raise CloudInferenceError(
            "Push request timed out.",
            status_code=504,
            retryable=True,
        )
    except httpx.RequestError as e:
        raise CloudInferenceError(
            f"Cannot connect to Photo Scorer service: {e!s}",
            status_code=503,
            retryable=True,
        )


async def pull_attributes(
    since: str | None = None, after_id: str | None = None
) -> dict:
    """Pull attribute records from cloud sync endpoint.

    Args:
        since: Cursor timestamp for incremental pull.
        after_id: Cursor record ID for pagination.

    Returns:
        Response dict with attributes list and next_cursor.
    """
    token = get_auth_token()
    if not token:
        raise AuthenticationError()

    params: dict[str, str] = {}
    if since:
        params["since"] = since
    if after_id:
        params["after_id"] = after_id

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{CLOUD_API_URL}/api/sync/attributes",
                headers={"Authorization": f"Bearer {token}"},
                params=params,
                timeout=60.0,
            )

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 401:
                raise AuthenticationError("Session expired. Please log in again.")
            else:
                detail = response.json().get("detail", "Pull failed")
                raise CloudInferenceError(str(detail), status_code=response.status_code)

    except httpx.TimeoutException:
        raise CloudInferenceError(
            "Pull request timed out.",
            status_code=504,
            retryable=True,
        )
    except httpx.RequestError as e:
        raise CloudInferenceError(
            f"Cannot connect to Photo Scorer service: {e!s}",
            status_code=503,
            retryable=True,
        )


async def get_sync_status() -> dict:
    """Get sync status from cloud.

    Returns:
        Response dict with last_sync and cloud_count.
    """
    token = get_auth_token()
    if not token:
        raise AuthenticationError()

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{CLOUD_API_URL}/api/sync/status",
                headers={"Authorization": f"Bearer {token}"},
                timeout=30.0,
            )

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 401:
                raise AuthenticationError("Session expired. Please log in again.")
            else:
                detail = response.json().get("detail", "Status check failed")
                raise CloudInferenceError(str(detail), status_code=response.status_code)

    except httpx.TimeoutException:
        raise CloudInferenceError(
            "Status request timed out.",
            status_code=504,
            retryable=True,
        )
    except httpx.RequestError as e:
        raise CloudInferenceError(
            f"Cannot connect to Photo Scorer service: {e!s}",
            status_code=503,
            retryable=True,
        )


async def extract_metadata(image_path: str, image_hash: str) -> dict:
    """Extract metadata from an image using the cloud API.

    Args:
        image_path: Path to the image file
        image_hash: SHA256 hash of the image

    Returns:
        Dictionary with description and location

    Raises:
        CloudInferenceError: If metadata extraction fails
        InsufficientCreditsError: If user has no credits
        AuthenticationError: If user is not authenticated
    """
    token = get_auth_token()
    if not token:
        raise AuthenticationError()

    image_base64 = await asyncio.to_thread(_encode_preview, image_path)

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{CLOUD_API_URL}/api/inference/metadata",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "image_data": image_base64,
                    "image_hash": image_hash,
                },
                timeout=60.0,
            )

            if response.status_code == 200:
                return response.json()
            elif response.status_code == 401:
                raise AuthenticationError("Session expired. Please log in again.")
            elif response.status_code == 402:
                raise InsufficientCreditsError()
            elif response.status_code == 429:
                raise CloudInferenceError(
                    "Rate limit exceeded. Please try again later.",
                    status_code=429,
                    retryable=True,
                )
            else:
                detail = response.json().get("detail", "Metadata extraction failed")
                raise CloudInferenceError(detail, status_code=response.status_code)

    except httpx.TimeoutException:
        raise CloudInferenceError(
            "Request timed out. Please try again.",
            status_code=504,
            retryable=True,
        )
    except httpx.RequestError as e:
        raise CloudInferenceError(
            f"Cannot connect to Photo Scorer service: {e!s}",
            status_code=503,
            retryable=True,
        )
