"""An offline quadratic correction from existing measurements. See QUADRATIC.md."""

import numpy as np

from .cross_direction import WIDTHS


def directions(
    packed: np.ndarray, widths: tuple[int, ...] = WIDTHS
) -> tuple[np.ndarray, ...]:
    """Recover directions within one trip. Each view has its own normalization."""
    if (
        packed.ndim != 2
        or len(packed) < 2
        or not widths
        or min(widths) < 1
        or packed.shape[1] != sum(widths)
        or not np.isfinite(packed).all()
    ):
        raise ValueError("Expected complete finite visual fields for one trip.")
    out = []
    for field in np.split(packed, np.cumsum(widths)[:-1], axis=1):
        block = field.astype(np.float32)
        block -= block.mean(0, dtype=np.float64).astype(np.float32)
        length = np.linalg.norm(block, axis=1, keepdims=True)
        block /= np.maximum(length, 1e-8)
        out.append(block)
    return tuple(out)


def kernel(left: tuple[np.ndarray, ...], right: tuple[np.ndarray, ...]) -> np.ndarray:
    """Average of within-view squared cosines for a rectangular block."""
    if not left or not right:
        raise ValueError("Expected at least one pair of views.")
    result = np.zeros((len(left[0]), len(right[0])), dtype=np.float32)
    for a, b in zip(left, right, strict=True):
        if a.ndim != 2 or b.ndim != 2 or (len(a), len(b)) != result.shape:
            raise ValueError("Rows must be aligned across views.")
        block = a @ b.T
        np.square(block, out=block)
        result += block
    return result / len(left)


def project(x: np.ndarray, root: np.ndarray) -> np.ndarray:
    """Project out the per-album intercept in weighted coordinates.

    Axes are trip, photo, and optionally one or more fitting problems.
    A zero-weight trip contributes neither responses nor predictor values.
    """
    if x.ndim < 2 or x.shape != root.shape:
        raise ValueError("Expected matching weights and values by trip and photo.")
    total = np.sum(root * root, axis=1, keepdims=True)
    along = np.sum(x * root, axis=1, keepdims=True)
    mean = np.divide(
        along, total, out=np.zeros_like(along, dtype=float), where=total > 0
    )
    return np.where(root > 0, x - root * mean, 0.0)


def equations(
    probability: np.ndarray, votes: np.ndarray, train: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Return the square roots of curvature weights and projected responses."""
    if (
        probability.ndim != 2
        or probability.shape != votes.shape
        or train.shape != probability.shape[:1]
        or train.dtype != bool
        or not train.any()
        or not ((probability > 0) & (probability < 1)).all()
    ):
        raise ValueError("Invalid probabilities, targets or training mask.")
    p, y = probability[train], votes[train]
    if not ((y >= 0) & (y <= 1)).all() or not np.allclose(
        y.sum(1), p.sum(1), atol=1e-5, rtol=0
    ):
        raise ValueError("Training votes must agree with the prior review budget.")
    root, rhs = np.zeros((2, *probability.shape), dtype=float)
    root[train] = np.sqrt(p * (1.0 - p))
    rhs[train] = (y - p) / root[train]
    return root, project(rhs, root)


def coefficients(solution: np.ndarray, root: np.ndarray) -> np.ndarray:
    """Photo weights to use in prediction. Excluded trips have zero weight."""
    return project(solution, root) * root


def operator(
    solution: np.ndarray,
    prediction: np.ndarray,
    root: np.ndarray,
    penalty: np.ndarray | float,
) -> np.ndarray:
    """Apply the symmetric dual matrix after multiplying coefficients by K."""
    return penalty * solution + project(root * prediction, root)
