"""Directional changes relative to other photos, from cached numbers alone."""

import numpy as np

from .cross_view import GROUPS, leave_one_out, kernels

WIDTHS = (1152, 768, 2048, 2048, 1024, 768)
VARIANTS = (
    "control",
    "style",
    "style_unit",
    "subject",
    "subject_unit",
    "all",
    "all_unit",
)


def balanced(vectors: np.ndarray, widths: tuple[int, ...] = WIDTHS) -> np.ndarray:
    """Give each set of measurements equal weight within a single trip."""
    if (
        vectors.ndim != 2
        or len(vectors) < 2
        or not widths
        or min(widths) < 1
        or sum(widths) != vectors.shape[1]
        or not np.isfinite(vectors).all()
    ):
        raise ValueError("Expected finite measurements partitioned by view.")
    out = np.array(vectors, dtype=np.float32, copy=True)
    out -= out.mean(0, dtype=np.float64).astype(np.float32)
    for field in np.split(out, np.cumsum(widths)[:-1], axis=1):
        field /= max(
            float(np.linalg.norm(field)) * np.sqrt(len(widths) / len(out)), 1e-8
        )
    return out


def operators(x: np.ndarray, similarity: np.ndarray) -> np.ndarray:
    """Return seven maps acting on photos, without duplicating descriptors."""
    if x.ndim != 2 or not np.isfinite(x).all():
        raise ValueError("Expected one finite vector per photo.")
    views = kernels(similarity)
    if views.shape[1] != len(x):
        raise ValueError("The similarities and measurements must cover the same trip.")
    eye = np.eye(len(x))
    maps = [eye]
    values = x.astype(float)
    gram = values @ values.T
    for group in GROUPS:
        residual = eye - leave_one_out(views[list(group)].mean(0))
        length_sq = np.einsum("ij,ij->i", residual @ gram, residual).clip(min=0)
        rms = np.sqrt(length_sq.mean())
        maps.append(residual / rms if rms > 1e-7 else np.zeros_like(eye))
        norm = np.sqrt(length_sq)[:, None]
        maps.append(
            np.divide(residual, norm, out=np.zeros_like(eye), where=norm > 1e-7)
        )
    return np.stack(maps)


def project(
    maps: np.ndarray, values: np.ndarray, *, reverse: bool = False
) -> np.ndarray:
    """Multiply by each row map or its transpose, in the order of VARIANTS."""
    if (
        values.ndim != 3
        or maps.shape
        != (values.shape[0], len(VARIANTS), values.shape[1], values.shape[1])
        or values.shape[-1] % len(VARIANTS)
        or not values.shape[-1]
    ):
        raise ValueError("Expected one block of columns per map.")
    fields = values.reshape(*values.shape[:2], len(VARIANTS), -1).swapaxes(1, 2)
    if reverse:
        maps = maps.swapaxes(-1, -2)
    return (maps @ fields).swapaxes(1, 2).reshape(values.shape)


def curvature(weights: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Apply the logistic Hessian after eliminating one intercept per trip.

    For one trip and one task this is diag(w) - w w' / sum(w). Zero
    weights remove the entire trip, including its effect on the intercept.
    """
    if (
        weights.shape != values.shape
        or values.ndim != 3
        or not np.all((weights >= 0) & (weights <= 0.25))
    ):
        raise ValueError("Expected one logistic variance per entry.")
    total = weights.sum(1, keepdims=True)
    center = np.divide(
        (weights * values).sum(1, keepdims=True),
        total,
        out=np.zeros_like(total, dtype=np.result_type(weights, values, np.float32)),
        where=total > 0,
    )
    return weights * (values - center)
