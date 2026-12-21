"""Shared scoring and cache logic for CLI runs and offline rescoring."""

import logging
from datetime import datetime, timezone

from photo_score.config import ScoringConfig
from photo_score.inference.base import InferenceClient, ReviewClient
from photo_score.inference.errors import InferenceError
from photo_score.inference.quick import QuickClient
from photo_score.inference.schemas import MetadataResponse, PhotoReview
from photo_score.ingestion.metadata import extract_exif
from photo_score.scoring.explanations import ExplanationGenerator
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.cache import Cache
from photo_score.storage.models import (
    ImageMetadata,
    ImageRecord,
    NormalizedAttributes,
    ScoringResult,
)

logger = logging.getLogger(__name__)


def saved_review(
    cache: Cache, image_id: str, model_name: str, model_version: str
) -> PhotoReview | None:
    """Optional feedback must never invalidate a usable set of ratings."""
    try:
        stored = cache.get_inference(image_id, model_name, model_version)
        return PhotoReview.model_validate(stored.raw_response) if stored else None
    except (TypeError, ValueError):
        return None


def saved_attributes(
    cache: Cache,
    image_id: str,
    model_name: str,
    model_version: str,
    *,
    repair: bool = False,
) -> NormalizedAttributes | None:
    """Reuse a completed review even if saving its separate ratings was interrupted."""
    key = image_id, model_name, model_version
    damaged = None
    try:
        attrs = cache.get_attributes(*key)
        if attrs is not None or model_name == QuickClient.model_name:
            return attrs
    except ValueError as exc:
        # A valid review can also recover an unreadable ratings row.
        damaged = exc
    try:
        stored = cache.get_inference(*key)
        if stored is None:
            if damaged:
                raise damaged
            return None
        review = PhotoReview.model_validate(stored.raw_response)
        attrs = review.attributes(*key)
        attrs.scored_at = stored.created_at.astimezone(timezone.utc)
    except (TypeError, ValueError) as exc:
        if model_name.startswith("local/"):
            return None
        # A corrupt paid review must not silently become a new purchase.
        raise ValueError("Saved review is damaged. No new review requested.") from exc
    if repair:
        cache.store_attributes(attrs)
    return attrs


class ScoringPipeline:
    """Without a client this pipeline only reads cached data."""

    def __init__(
        self,
        config: ScoringConfig,
        cache: Cache,
        client: InferenceClient | ReviewClient | None = None,
    ):
        self.client = client
        self.cache = cache
        self.reducer = ScoringReducer(config)
        self.explainer = ExplanationGenerator(config)
        self.name = client.model_name if client else config.model.name
        self.version = client.model_version if client else config.model.version
        self.hits = self.misses = 0

    def _attributes(self, image: ImageRecord) -> NormalizedAttributes | None:
        key = (image.image_id, self.name, self.version)
        needs_review_lock = isinstance(self.client, ReviewClient)
        if needs_review_lock:
            try:
                attrs = self.cache.get_attributes(*key)
            except ValueError:
                # Check the original response under the lock before any repair.
                attrs = None
        else:
            attrs = saved_attributes(self.cache, *key)
        if attrs is not None:
            self.hits += 1
            return attrs

        if needs_review_lock:
            with self.cache.review_slot(*key):
                # Another process may have completed the review while we waited.
                image.require_current()
                attrs = saved_attributes(self.cache, *key, repair=True)
                if attrs is not None:
                    self.hits += 1
                    return attrs
                return self._new_attributes(image)
        return self._new_attributes(image)

    def _new_attributes(self, image: ImageRecord) -> NormalizedAttributes | None:
        self.misses += 1
        if self.client is None:
            return None
        if isinstance(self.client, ReviewClient):
            attrs, review = self.client.analyze_photo(
                image.image_id, image.file_path, self.version
            )
            image.require_current()
            self.cache.store_inference(
                image.image_id, self.name, self.version, review.model_dump()
            )
            self._save_metadata(image, review)
        else:
            attrs = self.client.analyze_image(
                image.image_id, image.file_path, self.version
            )
        attrs.scored_at = datetime.now(timezone.utc)
        image.require_current()
        self.cache.store_attributes(attrs)
        return attrs

    def process(self, image: ImageRecord) -> ScoringResult | None:
        image.require_current()
        attrs = self._attributes(image)
        if attrs is None:
            return None

        result = self.reducer.compute_scores(image.image_id, image.relative_path, attrs)
        result.explanation = self.explainer.generate(
            attrs, result.contributions, result.final_score
        )
        stored = saved_review(self.cache, image.image_id, self.name, self.version)
        if stored:
            result.critique = stored.critique
            result.tip = stored.tip
        result.metadata = self.cache.get_metadata(
            image.image_id, model_name=self._metadata_key
        )
        if result.metadata is None:
            # Older releases stored metadata under the model ID alone.
            result.metadata = self.cache.get_metadata(
                image.image_id, model_name=self.name
            )
        if result.metadata is None and self.client is not None:
            try:
                if isinstance(self.client, ReviewClient):
                    # Repair an incomplete cache from the saved review or EXIF.
                    # A missing caption never justifies a second paid request.
                    vision = stored or MetadataResponse(description="")
                else:
                    vision = self.client.analyze_metadata(image.file_path)
                result.metadata = self._save_metadata(image, vision)
            except (InferenceError, OSError, ValueError) as exc:
                logger.warning("Missing metadata for %s: %s", image.filename, exc)
        if result.metadata is None and stored:
            # A cache-only export can recover the caption without opening the file.
            result.metadata = ImageMetadata(
                description=stored.description,
                location_name=stored.location_name,
                location_country=stored.location_country,
            )
        return result

    @property
    def _metadata_key(self) -> str:
        # Keep CLI metadata separate from desktop sync even when both use Gemini.
        return f"{self.name}@{self.version}"

    def _save_metadata(
        self, image: ImageRecord, vision: MetadataResponse
    ) -> ImageMetadata:
        exif = extract_exif(image.file_path) or {}
        metadata = ImageMetadata(
            date_taken=exif.get("timestamp"),
            latitude=exif.get("latitude"),
            longitude=exif.get("longitude"),
            description=vision.description,
            location_name=vision.location_name,
            location_country=vision.location_country,
        )
        image.require_current()
        self.cache.store_metadata(
            image.image_id, metadata, model_name=self._metadata_key
        )
        return metadata
