"""Data models for photo scoring."""

from datetime import datetime
from os import stat_result
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field, PrivateAttr


class PhotoChangedError(RuntimeError):
    """Source bytes may no longer correspond to a discovery hash."""


class ImageRecord(BaseModel):
    """Represents a discovered image file."""

    image_id: str = Field(description="SHA256 hash of file contents")
    file_path: Path = Field(description="Absolute path to the image file")
    relative_path: str = Field(description="Path relative to input directory")
    filename: str = Field(description="Image filename")
    discovered_at: datetime = Field(default_factory=datetime.now)
    _source: stat_result | None = PrivateAttr(default=None)

    def track_source(self, before_hash: stat_result) -> None:
        """Track the original file locally without serializing its filesystem identity."""
        self._source = before_hash
        self.require_current()

    def require_current(self) -> None:
        """Reject a queued file replaced or edited since discovery."""
        before = self._source
        if before is None:
            return  # A cache-only record may have no local file.
        message = "A photo changed. Refresh the folder before trying again."
        try:
            now = self.file_path.stat()
        except OSError as exc:
            raise PhotoChangedError(message) from exc
        if (
            before.st_ino != now.st_ino
            or before.st_dev != now.st_dev
            or before.st_size != now.st_size
            or before.st_mtime_ns != now.st_mtime_ns
            or before.st_ctime_ns != now.st_ctime_ns
        ):
            raise PhotoChangedError(message)


class RawInferenceResult(BaseModel):
    """Raw response from vision model inference."""

    image_id: str
    model_name: str
    model_version: str
    raw_response: dict
    created_at: datetime = Field(default_factory=datetime.now)


class NormalizedAttributes(BaseModel):
    """Normalized image attributes, all values in [0, 1] range."""

    image_id: str

    # Aesthetic attributes
    composition: float = Field(ge=0.0, le=1.0)
    subject_strength: float = Field(ge=0.0, le=1.0)
    visual_appeal: float = Field(ge=0.0, le=1.0)

    # Technical attributes
    sharpness: float = Field(ge=0.0, le=1.0)
    exposure_balance: float = Field(ge=0.0, le=1.0)
    noise_level: float = Field(ge=0.0, le=1.0)

    # Metadata
    model_name: str = Field(default="unknown")
    model_version: str = Field(default="unknown")
    scored_at: Optional[datetime] = None


class ImageMetadata(BaseModel):
    """Metadata extracted from an image."""

    # From EXIF
    date_taken: Optional[datetime] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    # From vision model
    description: Optional[str] = None
    location_name: Optional[str] = None
    location_country: Optional[str] = None


class ScoringResult(BaseModel):
    """Result of scoring an image."""

    image_id: str
    image_path: str
    final_score: float = Field(ge=0.0, le=100.0)
    technical_score: float = Field(ge=0.0, le=1.0)
    aesthetic_score: float = Field(ge=0.0, le=1.0)
    attributes: NormalizedAttributes
    contributions: dict[str, float]
    explanation: str = ""
    critique: str = ""
    tip: str = ""
    metadata: Optional[ImageMetadata] = None
