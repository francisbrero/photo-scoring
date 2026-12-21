"""Fit independent linear adjustments on cached context vectors in small blocks.

Only numeric vectors enter here. Each block contains a whole number of trips.
See DETAILS-IN-CONTEXT.md for the precise inputs and exclusions.
"""

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from .context_details import LAYERS, SUMMARIES

GROUPS = {
    **{
        f"{name}{layer}": (4 * j + i,)
        for j, layer in enumerate(LAYERS)
        for i, name in enumerate(SUMMARIES)
    },
    **{f"{name}All": tuple(range(i, 16, 4)) for i, name in enumerate(SUMMARIES)},
    "late": (12, 13, 14, 15),
}


def exclusions(folds: np.ndarray, available: np.ndarray) -> np.ndarray:
    """Return one mask per region. Row zero is the non-training pilot."""
    if (
        folds.ndim != 1
        or available.shape != folds.shape
        or available.dtype != bool
        or set(folds) != set(range(5))
    ):
        raise ValueError("Expected five regions and a record flag per trip.")
    mask = available & (folds != np.arange(5)[:, None])
    mask[:, 0] = False
    if not mask.any(1).all():
        raise ValueError("No training examples for at least one fold.")
    return mask


def standardize(raw: np.ndarray) -> np.ndarray:
    """Center each summary within a trip and set RMS row length to one."""
    if (
        raw.ndim != 3
        or raw.shape[1] != 16
        or raw.shape[0] < 2
        or raw.shape[2] < 1
        or not np.isfinite(raw).all()
    ):
        raise ValueError("Expected sixteen finite vectors for each photograph.")
    values = np.asarray(raw, dtype=np.float32).transpose(1, 0, 2).copy()
    values -= values.mean(1, keepdims=True)
    lengths = np.linalg.norm(values, axis=(1, 2), keepdims=True) / np.float32(
        np.sqrt(len(raw))
    )
    values /= lengths.clip(min=1e-10)
    return values


def group_blocks(fields: np.ndarray) -> Iterator[tuple[str, np.ndarray]]:
    """Construct just one of the larger concatenations at a time."""
    if fields.ndim != 3 or fields.shape[0] != 16:
        raise ValueError("Expected sixteen blocks.")
    for name, ids in GROUPS.items():
        if len(ids) == 1:
            yield name, fields[ids[0]]
        else:
            combined = np.concatenate([fields[i] for i in ids], axis=1)
            combined *= 0.5
            yield name, combined


def targets(
    votes: np.ndarray, first_ten: np.ndarray, prior: np.ndarray, train: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Starting residuals and curvatures, with zeros for every excluded row."""
    shape = votes.shape[:2]
    if (
        votes.ndim != 3
        or votes.shape[2] != 3
        or first_ten.shape != shape
        or prior.shape != (5, *shape, 5)
        or train.shape != (5, shape[0])
        or train.dtype != bool
        or any(not np.all((0 <= v) & (v <= 1)) for v in (votes, first_ten, prior))
    ):
        raise ValueError("Expected aligned probabilities and five training masks.")
    target = np.dstack(
        (votes, first_ten, votes[:, :, 1].astype(float) ** 2, votes[:, :, 1])
    )
    p = np.empty((*prior.shape[:-1], 6), dtype=float)
    p[..., :5] = prior
    p[..., 5] = 0.1

    def mask(x: np.ndarray) -> np.ndarray:
        x *= train[:, :, None, None]
        return x.transpose(1, 2, 0, 3).reshape(-1, 30).astype(np.float32)

    return mask(target[None] - p), mask(p * (1 - p))


@dataclass
class Iteration:
    """Parallel conjugate gradients, one weighted ridge problem per column."""

    beta: np.ndarray
    residual: np.ndarray
    direction: np.ndarray

    @classmethod
    def start(cls, right: np.ndarray) -> "Iteration":
        if right.ndim != 2 or not np.isfinite(right).all():
            raise ValueError("Expected finite right-hand sides.")
        return cls(np.zeros_like(right), right.copy(), right.copy())

    def step(self, product: np.ndarray) -> None:
        """Advance using X.T @ (weights * (X @ direction)) + 1.5 * direction."""
        if product.shape != self.direction.shape or not np.isfinite(product).all():
            raise ValueError("Invalid system product.")
        sq = (self.residual**2).sum(0)
        denom = (self.direction * product).sum(0)
        if ((sq > 1e-14) & (denom <= 0)).any():
            raise ValueError("Expected a positive definite system.")
        step = sq / denom.clip(min=1e-14)
        self.beta += self.direction * step
        self.residual -= product * step
        ratio = (self.residual**2).sum(0) / sq.clip(min=1e-14)
        self.direction *= ratio
        self.direction += self.residual
