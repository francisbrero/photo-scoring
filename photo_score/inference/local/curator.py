"""Lightweight, on-device aesthetic ranking. Only installation accesses the network."""

import base64
import hashlib
import itertools
import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from struct import Struct
from zipfile import ZipFile

import httpx
from PIL import Image
from pydantic import BaseModel, Field

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.image_utils import prepare_preview
from photo_score.inference.local.model_manager import DEFAULT_MODEL_DIR

MODEL = "local/clip-vit-l14-ava"
REVISION = "curator-v1"
EMBEDDING = Struct("<768f")


@dataclass(frozen=True)
class Artifact:
    filename: str
    url: str
    size: int
    sha256: str

    def valid(self, path: Path) -> bool:
        if not path.is_file() or path.stat().st_size != self.size:
            return False
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == self.sha256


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


def _download(client: httpx.Client, item: Artifact, folder: Path) -> None:
    dest = folder / item.filename
    if item.valid(dest):
        return
    part = dest.with_suffix(".part")
    offset = part.stat().st_size if part.exists() else 0
    if offset >= item.size:
        if item.valid(part):
            part.replace(dest)
            return
        offset = 0

    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with client.stream("GET", item.url, headers=headers) as response:
        response.raise_for_status()
        if response.status_code == 206:
            if not response.headers.get("content-range", "").startswith(
                f"bytes {offset}-"
            ):
                raise OSError("Unexpected model download range.")
        else:
            offset = 0  # The host may not support resuming a partial file.
        with part.open("ab" if offset else "wb") as file:
            for chunk in response.iter_bytes(256 * 1024):
                if file.tell() + len(chunk) > item.size:
                    raise OSError("Unexpected model size.")
                file.write(chunk)
    if not item.valid(part):
        raise OSError("Curator download failed verification. Retry to finish setup.")
    part.replace(dest)


class CuratorManager:
    """A pinned set of local weights shared by the desktop and CLI."""

    def __init__(self, model_dir: Path = DEFAULT_MODEL_DIR):
        self.path = model_dir / REVISION

    def is_model_available(self) -> bool:
        try:
            return all(
                (self.path / f.filename).stat().st_size == f.size for f in ARTIFACTS
            )
        except OSError:
            return False

    def download_model(self) -> Path:
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        with httpx.Client(follow_redirects=True, timeout=180) as client:
            for item in ARTIFACTS:
                _download(client, item, self.path)
        return self.path

    def downloaded(self) -> int:
        total = 0
        for item in ARTIFACTS:
            dest = self.path / item.filename
            part = dest.with_suffix(".part")
            if part.exists():
                total += min(item.size, part.stat().st_size)
            elif dest.is_file():
                total += min(item.size, dest.stat().st_size)
        return total

    def delete_model(self) -> None:
        if self.path.is_dir():
            shutil.rmtree(self.path)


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
