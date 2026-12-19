"""Lightweight, on-device aesthetic ranking. Only installation accesses the network."""

import base64
import itertools
import math
from pathlib import Path
from struct import Struct
from zipfile import ZipFile

from PIL import Image
from pydantic import BaseModel, Field

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.image_utils import prepare_preview
from photo_score.inference.local.artifacts import Artifact, CheckpointManager
from photo_score.inference.local.model_manager import DEFAULT_MODEL_DIR

MODEL = "local/clip-vit-l14-ava"
REVISION = "curator-v1"
EMBEDDING = Struct("<768f")


VISION = Artifact(
    "vision.onnx",
    "https://huggingface.co/Xenova/clip-vit-large-patch14/resolve/"
    "c307790166907339eed5a9a53a249af534102536/onnx/vision_model_int8.onnx",
    306_348_752,
    "d6eac98fc74a89ef2e50ba635c6b4c7f005dd324dcc6aeb6be89872f58d7b3fd",
)
HEAD = Artifact(
    "ava-relu.pth",
    "https://raw.githubusercontent.com/christophschuhmann/improved-aesthetic-predictor/"
    "6934dd81792f086e613a121dbce43082cb8be85e/ava+logos-l14-reluMSE.pth",
    3_714_887,
    "0af3254c651d55b7ea851429c20f26ec880bb0169805a4df85b814bd7966f3e4",
)
ARTIFACTS = (VISION, HEAD)
TOTAL_BYTES = sum(item.size for item in ARTIFACTS)


class CuratorManager(CheckpointManager):
    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR):
        super().__init__(model_dir, REVISION, ARTIFACTS)


class Assessment(BaseModel):
    """Normalized aesthetic score and one reusable 768-dimensional CLIP vector."""

    score: float = Field(ge=0, le=1)
    embedding: str = Field(
        min_length=4096, max_length=4096, pattern=r"^[a-zA-Z0-9+/]+$"
    )

    def vector(self) -> tuple[float, ...]:
        """Decode a cached unit vector only for rankings that need the pixels' features."""
        values = EMBEDDING.unpack(base64.b64decode(self.embedding, validate=True))
        norm = math.hypot(*values)
        if not math.isfinite(norm) or not math.isclose(norm, 1, abs_tol=1e-4):
            raise ValueError("Invalid Curator feature vector.")
        return values


class Curator:
    """Use one normalized CLIP representation and the AVA+Logos ReLU head."""

    def __init__(self, manager: CuratorManager | None = None):
        self.manager = manager or CuratorManager()
        self.session = None

    def load(self) -> None:
        if self.session is not None:
            return
        if not self.manager.is_model_available():
            raise ModelNotAvailableError(
                "Install Curator first with photo-score models download --curator."
            )
        root = self.manager.path
        if not all(item.valid(root / item.filename) for item in ARTIFACTS):
            raise ModelNotAvailableError(
                "Curator weights changed. Download them again."
            )

        try:
            import numpy as np
            import onnxruntime as ort
        except ImportError as exc:
            raise LocalInferenceError(
                "Install the local runtime using uv run --extra curator photo-score."
            ) from exc

        # The verified checkpoint is a ZIP. Read only the ten little-endian
        # float buffers in layer order. Never execute or deserialize data.pkl.
        self.layers = []
        sizes = (768, 1024, 128, 64, 16, 1)
        with ZipFile(root / HEAD.filename) as archive:
            for index, (width, height) in enumerate(itertools.pairwise(sizes)):
                weight, bias = (
                    np.frombuffer(
                        archive.read(f"archive/data/{2 * index + i}"), dtype="<f4"
                    )
                    for i in (0, 1)
                )
                self.layers.append(
                    (weight.reshape(height, width), bias.reshape(height))
                )

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(root / VISION.filename),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def assess(self, path: Path) -> Assessment:
        self.load()
        import numpy as np

        try:
            with Image.open(path) as source:
                # Decode large JPEGs at reduced resolution. Include the whole
                # composition, including the edges of wide and tall frames.
                if source.format == "JPEG":
                    source.draft("RGB", (448, 448))
                with prepare_preview(source) as image:
                    tile = image.convert("RGB").resize(
                        (224, 224), Image.Resampling.BICUBIC
                    )
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise InvalidReview("Unable to read this photo.") from exc

        pixels = np.asarray(tile, np.float32) / 255
        mean = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
        std = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
        inputs = ((pixels - mean) / std).transpose(2, 0, 1)[None]
        vector = self.session.run(None, {"pixel_values": inputs})[0][0]
        vector = vector / max(1e-8, np.linalg.norm(vector))
        x = vector
        for weight, bias in self.layers[:-1]:
            x = np.maximum(0, weight @ x + bias)
        weight, bias = self.layers[-1]
        score = float((weight @ x + bias)[0])
        if not np.isfinite(score):
            raise InvalidReview("Invalid Curator prediction.")
        if tile.getcolors(maxcolors=1) is not None:
            score = 0
        return Assessment(
            score=min(max(score / 10, 0), 1),
            embedding=base64.b64encode(vector.astype("<f4").tobytes()).decode("ascii"),
        )
