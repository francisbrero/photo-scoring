"""Cache intermediate measurements separately from ordinary scene vectors."""

import base64
from math import prod

import numpy as np
from pydantic import BaseModel, Field, model_validator

MODEL = "local/scene-stages"
REVISION = "scene-stages-v1"
PE_SHAPE = (19, 1024)
FG_SHAPE = (10, 768)


def _encoded_size(shape: tuple[int, int]) -> int:
    return 4 * ((2 * prod(shape) + 2) // 3)


def _pack(values: np.ndarray, shape: tuple[int, int]) -> str:
    if values.shape != shape or values.dtype.kind not in "fiu":
        raise ValueError("Invalid scene stage shape or type.")
    with np.errstate(over="ignore"):
        stored = values.astype("<f2", copy=False)
    return base64.b64encode(stored.tobytes()).decode("ascii")


def _unpack(encoded: str, shape: tuple[int, int]) -> np.ndarray:
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) != 2 * prod(shape) or base64.b64encode(raw).decode("ascii") != encoded:
        raise ValueError("Invalid scene stage encoding.")
    values = np.frombuffer(raw, dtype="<f2").reshape(shape)
    norms = np.linalg.norm(values.astype(np.float32), axis=1)
    if not np.isfinite(norms).all() or np.any(np.abs(norms - 1) > 0.001):
        raise ValueError("Invalid scene stage norm.")
    # Keep the exact half-precision rows. Ranking normalizes them in float32.
    return values


class Assessment(BaseModel):
    """Per-photo stage summaries extracted by the existing scene encoders."""

    perception: str = Field(
        min_length=_encoded_size(PE_SHAPE), max_length=_encoded_size(PE_SHAPE)
    )
    aesthetics: str = Field(
        min_length=_encoded_size(FG_SHAPE), max_length=_encoded_size(FG_SHAPE)
    )

    @classmethod
    def from_vectors(
        cls, perception: np.ndarray, aesthetics: np.ndarray
    ) -> "Assessment":
        return cls(
            perception=_pack(perception, PE_SHAPE),
            aesthetics=_pack(aesthetics, FG_SHAPE),
        )

    @model_validator(mode="after")
    def validate_embeddings(self) -> "Assessment":
        self.vectors()
        return self

    def vectors(self) -> tuple[np.ndarray, np.ndarray]:
        return _unpack(self.perception, PE_SHAPE), _unpack(self.aesthetics, FG_SHAPE)
