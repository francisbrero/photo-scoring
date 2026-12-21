"""Optional on-device PE-Core and FGAesQ features for the travel editor."""

import base64
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, model_validator

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.local import scene_stages, siglip
from photo_score.inference.local.artifacts import Artifact, CheckpointManager
from photo_score.inference.local.model_manager import DEFAULT_MODEL_DIR

MODEL = "local/scene-models"
REVISION = "scene-models-v1"
CHECKPOINTS = (
    Artifact(
        "model.safetensors",
        "https://huggingface.co/facebook/vit_pe_core_large_patch14_336_timm/resolve/"
        "efc7a02e408d4bfb1d0ba1c050a24ba4ecee79cd/model.safetensors",
        1_268_638_944,
        "f324a907b120a63307aa329afe4cd34e67cab5dcb81a2a7e94108c9ac81866b4",
    ),
    Artifact(
        "FGAesQ.pt",
        "https://huggingface.co/yzc002/FGAesQ/resolve/"
        "75df5481b05bf6d086df017aa2fb04be00aa39f9/FGAesQ.pt",
        599_232_198,
        "7249cd7066aae7067258cc28d13fef1a369693e557c2fd9ac172edfaebd1af65",
    ),
)


class SceneModelsManager(CheckpointManager):
    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR):
        super().__init__(model_dir, REVISION, CHECKPOINTS)


def _pack(vector: np.ndarray, size: int) -> str:
    if vector.shape != (size,) or vector.dtype.kind not in "fiu":
        raise ValueError("Invalid scene feature shape or type.")
    with np.errstate(over="ignore"):
        stored = vector.astype("<f2")
    return base64.b64encode(stored.tobytes()).decode("ascii")


def _unpack(encoded: str, size: int) -> np.ndarray:
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) != 2 * size or base64.b64encode(raw).decode("ascii") != encoded:
        raise ValueError("Invalid scene feature encoding.")
    vector = np.frombuffer(raw, dtype="<f2").astype(np.float32)
    norm = np.linalg.norm(vector)
    if not np.isfinite(norm) or abs(norm - 1) > 0.001:
        raise ValueError("Invalid scene feature norm.")
    return vector / norm


class Assessment(BaseModel):
    """Two independent unit vectors in the same precision used for ranking."""

    perception: str = Field(min_length=2732, max_length=2732)
    aesthetics: str = Field(min_length=2048, max_length=2048)

    @classmethod
    def from_vectors(
        cls, perception: np.ndarray, aesthetics: np.ndarray
    ) -> "Assessment":
        return cls(
            perception=_pack(perception, 1024), aesthetics=_pack(aesthetics, 768)
        )

    @model_validator(mode="after")
    def validate_embeddings(self) -> "Assessment":
        self.vectors()
        return self

    def vectors(self) -> tuple[np.ndarray, np.ndarray]:
        return _unpack(self.perception, 1024), _unpack(self.aesthetics, 768)


class SceneModels:
    def __init__(self, manager: SceneModelsManager | None = None):
        self.manager = manager or SceneModelsManager()
        self.encoder = None

    def load(self) -> None:
        if self.encoder is not None:
            return
        if not siglip.supported():
            raise ModelNotAvailableError(
                "Scene models require native Apple silicon and macOS 15 or later."
            )
        paths = tuple(self.manager.path / item.filename for item in CHECKPOINTS)
        if not self.manager.is_model_available() or not all(
            item.valid(path) for item, path in zip(CHECKPOINTS, paths, strict=True)
        ):
            raise ModelNotAvailableError(
                "Install or repair scene models with photo-score models download --scene-models."
            )
        try:
            from photo_score.inference.local._scene_mlx import Encoder
        except ImportError as exc:
            raise LocalInferenceError(
                "Install the local runtime using uv run --extra siglip photo-score."
            ) from exc
        self.encoder = Encoder(*paths)

    def assess(self, path: Path) -> Assessment:
        self.load()
        try:
            with Image.open(path) as source, ImageOps.exif_transpose(source) as image:
                return Assessment.from_vectors(*self.encoder.encode(image))
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise InvalidReview("Unable to read or encode this photo.") from exc

    def assess_with_stages(
        self, path: Path
    ) -> tuple[Assessment, scene_stages.Assessment]:
        """One pass through both encoders serves both offline scene rankings."""
        self.load()
        try:
            with Image.open(path) as source, ImageOps.exif_transpose(source) as image:
                a, b, pe, fg = self.encoder.encode_with_stages(image)
            return Assessment.from_vectors(a, b), scene_stages.Assessment.from_vectors(
                pe, fg
            )
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise InvalidReview("Unable to read or encode this photo.") from exc
