"""On-device AestheticSigLIP for the travel editor. Installation is explicit."""

import base64
import math
import platform
from pathlib import Path
from struct import Struct

from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.local.artifacts import Artifact, CheckpointManager
from photo_score.inference.local.model_manager import DEFAULT_MODEL_DIR

MODEL = "local/aesthetic-siglip"
REVISION = "siglip-v1"
CHECKPOINT = Artifact(
    "best.pt",
    "https://huggingface.co/somepago/AestheticSigLIP/resolve/"
    "25cb379f31159d4bae26c4314ec9482fea03dddd/best.pt",
    1_723_141_120,
    "1b6d3bc3711b4cb2c3eadbb92e2b9224aed0fad168d8b703ea11f23b5798eaab",
)
CHANNEL = Struct("<1152f")


def supported() -> bool:
    major = platform.mac_ver()[0].partition(".")[0]
    return platform.machine() == "arm64" and major.isdigit() and int(major) >= 15


class SiglipManager(CheckpointManager):
    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR):
        super().__init__(model_dir, REVISION, (CHECKPOINT,))


class Assessment(BaseModel):
    """The head's estimate and three independently normalized visual features."""

    score: float = Field(ge=0, le=1)
    embedding: str = Field(
        min_length=18432, max_length=18432, pattern=r"^[a-zA-Z0-9+/]+$"
    )

    def vectors(self) -> tuple[tuple[float, ...], ...]:
        raw = base64.b64decode(self.embedding, validate=True)
        blocks = tuple(CHANNEL.iter_unpack(raw))
        for values in blocks:
            norm = math.hypot(*values)
            if not math.isfinite(norm) or not math.isclose(norm, 1, abs_tol=1e-4):
                raise ValueError("Invalid SigLIP feature vector.")
        return blocks


class Siglip:
    def __init__(self, manager: SiglipManager | None = None):
        self.manager = manager or SiglipManager()
        self.encoder = None

    def load(self) -> None:
        if self.encoder is not None:
            return
        if not supported():
            raise ModelNotAvailableError(
                "SigLIP requires native Apple silicon and macOS 15 or later."
            )
        if not self.manager.is_model_available():
            raise ModelNotAvailableError(
                "Install SigLIP first with photo-score models download --siglip."
            )
        path = self.manager.path / CHECKPOINT.filename
        if not CHECKPOINT.valid(path):
            raise ModelNotAvailableError("SigLIP weights changed. Download them again.")
        try:
            from photo_score.inference.local._siglip_mlx import Encoder
        except ImportError as exc:
            raise LocalInferenceError(
                "Install the local runtime using uv run --extra siglip photo-score."
            ) from exc
        self.encoder = Encoder(path)

    def assess(self, path: Path) -> Assessment:
        self.load()
        try:
            with Image.open(path) as source:
                if source.format == "JPEG":
                    source.draft("RGB", (512, 512))
                with ImageOps.exif_transpose(source).convert("RGB") as image:
                    score, features = self.encoder.encode(image)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise InvalidReview("Unable to read or encode this photo.") from exc
        return Assessment(
            score=min(max(score / 10, 0), 1),
            embedding=base64.b64encode(features).decode("ascii"),
        )
