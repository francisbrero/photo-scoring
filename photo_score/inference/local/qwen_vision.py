"""On-device Qwen visual features for the optional two-model travel edit."""

import base64
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.local import siglip
from photo_score.inference.local.artifacts import Artifact, CheckpointManager
from photo_score.inference.local.model_manager import DEFAULT_MODEL_DIR

MODEL = "local/qwen3-vl-embedding-vision"
REVISION = "qwen3-vl-embedding-288-v1"
CHECKPOINT = Artifact(
    "model.safetensors",
    "https://huggingface.co/mlx-community/Qwen3-VL-Embedding-2B-4bit/resolve/"
    "c713a965783416b9467b419f2d14ca6445847455/model.safetensors",
    1_782_040_155,
    "ed5031253cd44b5943be0fea381046259d391083af8620ccc9c50cf58f4d4976",
)


class QwenVisionManager(CheckpointManager):
    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR):
        super().__init__(model_dir, REVISION, (CHECKPOINT,))


def normalized(vectors: np.ndarray) -> np.ndarray:
    """Restore unit lengths after the same half-precision round trip as training."""
    if vectors.shape[-2:] != (3, 2048) or vectors.dtype != np.dtype("<f2"):
        raise ValueError("Invalid visual features.")
    values = vectors.astype(np.float32)
    lengths = np.linalg.norm(values, axis=-1, keepdims=True)
    if not np.allclose(lengths, 1, atol=0.001):
        raise ValueError("Invalid visual features.")
    return values / lengths


class Assessment(BaseModel):
    """Three image descriptors. This model has no individual photo score."""

    embedding: str = Field(
        min_length=16384, max_length=16384, pattern=r"^[a-zA-Z0-9+/]+$"
    )

    @classmethod
    def from_vectors(cls, values: np.ndarray) -> "Assessment":
        if values.shape != (3, 2048):
            raise ValueError("Expected three Qwen visual features.")
        stored = values.astype("<f2")
        normalized(stored)
        return cls(embedding=base64.b64encode(stored.tobytes()).decode("ascii"))

    def vectors(self) -> np.ndarray:
        raw = base64.b64decode(self.embedding, validate=True)
        return normalized(np.frombuffer(raw, dtype="<f2").reshape(3, 2048))


def load_tower(checkpoint: Path):
    if not siglip.supported():
        raise ModelNotAvailableError(
            "Qwen Vision requires native Apple silicon and macOS 15 or later."
        )
    if not CHECKPOINT.valid(checkpoint):
        raise ModelNotAvailableError(
            "Install or repair Qwen Vision with photo-score models download --qwen-vision."
        )
    try:
        from photo_score.inference.local._qwen_image import Tower
    except ImportError as exc:
        raise LocalInferenceError(
            "Install the local runtime using uv run --extra siglip photo-score."
        ) from exc
    return Tower(checkpoint)


class QwenVision:
    def __init__(self, manager: QwenVisionManager | None = None):
        self.manager = manager or QwenVisionManager()
        self.encoder = None

    def load(self) -> None:
        if self.encoder is None:
            self.encoder = load_tower(self.manager.path / CHECKPOINT.filename)

    def assess(self, path: Path) -> Assessment:
        self.load()
        try:
            with Image.open(path) as source, ImageOps.exif_transpose(source) as image:
                return Assessment.from_vectors(self.encoder.encode(image))
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise InvalidReview("Unable to read or encode this photo.") from exc
