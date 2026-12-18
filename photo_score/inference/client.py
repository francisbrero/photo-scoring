"""OpenRouter API client for vision model inference."""

import logging
import os
import time
from pathlib import Path

import httpx
from pydantic import ValidationError

from photo_score.inference.errors import CloudInferenceError
from photo_score.inference.image_utils import (
    encode_image_base64,
    load_and_preprocess_image,
)
from photo_score.inference.parsing import extract_json_from_response
from photo_score.inference.prompts import (
    AESTHETIC_PROMPT,
    METADATA_PROMPT,
    REVIEW_PROMPT,
    TECHNICAL_PROMPT,
)
from photo_score.inference.schemas import (
    AestheticResponse,
    MetadataResponse,
    PhotoReview,
    TechnicalResponse,
)
from photo_score.models import CLI_REVISION, DEFAULT_VISION_MODEL
from photo_score.storage.models import NormalizedAttributes

logger = logging.getLogger(__name__)

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

MODEL_SCORING = DEFAULT_VISION_MODEL
MODEL_METADATA = DEFAULT_VISION_MODEL


class OpenRouterError(CloudInferenceError):
    """Error from OpenRouter API."""


class ProviderUnavailableError(OpenRouterError):
    """The provider, key or model is unavailable for the whole batch."""


class OpenRouterClient:
    """Client for OpenRouter vision model API."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str = DEFAULT_VISION_MODEL,
        model_version: str = CLI_REVISION,
    ):
        """Initialize client.

        Args:
            api_key: OpenRouter API key. Defaults to OPENROUTER_API_KEY env var.
            model_name: Model identifier for OpenRouter.
            model_version: Version string for this model configuration.
        """
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not self.api_key:
            raise CloudInferenceError(
                "OpenRouter API key required. Set OPENROUTER_API_KEY environment variable."
            )

        self.model_name = model_name
        self.model_version = model_version
        self.client = httpx.Client(timeout=120.0)

    def _load_and_encode_image(self, image_path: Path) -> tuple[str, str]:
        """Load image, resize if needed, and encode to base64.

        Returns:
            Tuple of (base64_data, media_type)
        """
        try:
            with load_and_preprocess_image(image_path) as img:
                return encode_image_base64(img)
        except (OSError, ValueError) as e:
            raise OpenRouterError(f"Unable to read {image_path.name}: {e}") from e

    def call_api(
        self,
        image_path: Path,
        prompt: str,
        model: str | None = None,
        max_tokens: int = 1024,
    ) -> dict:
        """Make API call with image and prompt.

        This is the primary method for making vision model API calls.
        Used by both internal methods and external modules (composite scorer, benchmark).

        Args:
            image_path: Path to image file.
            prompt: Text prompt for analysis.
            model: Model to use (defaults to self.model_name).
            max_tokens: Maximum tokens in response (default 1024).

        Returns:
            Parsed JSON response from model.
        """
        base64_data, media_type = self._load_and_encode_image(image_path)
        use_model = model or self.model_name

        payload = {
            "model": use_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{media_type};base64,{base64_data}"
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "max_tokens": max_tokens,
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        for attempt in range(4):
            try:
                response = self.client.post(
                    OPENROUTER_API_URL, json=payload, headers=headers
                )
            except httpx.TransportError as e:
                if attempt == 3:
                    raise ProviderUnavailableError("OpenRouter unavailable") from e
            else:
                if response.status_code == 200:
                    break
                if attempt == 3 or response.status_code not in (
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    code = response.status_code
                    if code in (401, 402, 403, 404, 429) or code >= 500:
                        reason = {
                            401: "Check OPENROUTER_API_KEY.",
                            402: "Check OpenRouter credits.",
                            403: "Check model access.",
                            404: f"Check model ID and availability ({use_model}).",
                            429: "Rate limit reached. Retry later.",
                        }.get(code, "Service unavailable. Retry later.")
                        raise ProviderUnavailableError(
                            f"OpenRouter HTTP {code}. {reason}"
                        )
                    raise OpenRouterError(f"OpenRouter returned HTTP {code}")
            time.sleep(2**attempt)

        try:
            result = response.json()
            content = result["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("Missing content")
            return extract_json_from_response(content)
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise OpenRouterError("Invalid or incomplete OpenRouter response") from e

    def analyze_aesthetic(self, image_path: Path) -> AestheticResponse:
        """Analyze aesthetic qualities of an image."""
        result = self.call_api(image_path, AESTHETIC_PROMPT)
        try:
            return AestheticResponse.model_validate(result)
        except ValidationError as e:
            raise OpenRouterError(f"Invalid aesthetic response: {e}")

    def analyze_technical(self, image_path: Path) -> TechnicalResponse:
        """Analyze technical qualities of an image."""
        result = self.call_api(image_path, TECHNICAL_PROMPT)
        try:
            return TechnicalResponse.model_validate(result)
        except ValidationError as e:
            raise OpenRouterError(f"Invalid technical response: {e}")

    def analyze_metadata(self, image_path: Path) -> MetadataResponse:
        """Retrieve metadata separately if only the attributes are cached."""
        result = self.call_api(image_path, METADATA_PROMPT)
        try:
            return MetadataResponse.model_validate(result)
        except ValidationError as e:
            raise OpenRouterError("Invalid metadata response") from e

    def analyze_photo(
        self, image_id: str, image_path: Path, model_version: str
    ) -> tuple[NormalizedAttributes, PhotoReview]:
        result = self.call_api(image_path, REVIEW_PROMPT)
        try:
            review = PhotoReview.model_validate(result)
        except ValidationError as e:
            raise OpenRouterError("Incomplete or out-of-range photo review") from e
        return review.attributes(image_id, self.model_name, model_version), review

    def analyze_image(
        self, image_id: str, image_path: Path, model_version: str
    ) -> NormalizedAttributes:
        return self.analyze_photo(image_id, image_path, model_version)[0]

    def close(self) -> None:
        """Close the HTTP client."""
        self.client.close()

    def __enter__(self) -> "OpenRouterClient":
        return self

    def __exit__(self, *args) -> None:
        self.close()
