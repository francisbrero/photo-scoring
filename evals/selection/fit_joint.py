"""Fit the two linear components of the joint opening on eligible albums.

Both routines take ownership of one writable float64 design matrix. They
precondition it in place so the full fit needs just one 43,000-row matrix.
The intercept is immaterial after standardizing predictions per trip.
"""

import numpy as np
from scipy.linalg import cholesky, solve_triangular
from scipy.optimize import minimize
from scipy.special import expit

from .fit_opening import loss


def _prepare(
    design: np.ndarray,
    targets: np.ndarray,
    strength: float,
    curvature: float,
    floor: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    if (
        design.ndim != 3
        or design.shape[:2] != targets.shape[:2]
        or not len(design)
        or design.shape[1] != 100
        or not design.shape[2]
        or design.dtype != np.float64
        or not design.flags.c_contiguous
        or not design.flags.writeable
        or not np.isfinite(design).all()
        or not np.all((0 <= targets) & (targets <= 1))
    ):
        raise ValueError(
            "Expected a writable full matrix and valid targets for 100-photo albums."
        )
    k = design.shape[2]
    x = design.reshape(-1, k)
    x -= x.mean(axis=0)
    scale = np.maximum(np.sqrt(np.einsum("ij,ij->j", x, x) / len(x)), floor)
    x /= scale
    factor = cholesky(curvature * (x.T @ x) + strength * np.eye(k), lower=True)
    inverse = solve_triangular(factor, np.eye(k), lower=True)
    penalty = strength * (inverse @ inverse.T)
    for start in range(0, len(x), 1024):
        rows = x[start : start + 1024]
        rows[:] = rows @ inverse.T
    return x, inverse.T / scale[:, None], penalty


def five(design: np.ndarray, votes: np.ndarray) -> np.ndarray:
    """Fit the per-album five-choice objective. Consumes the supplied design."""
    if votes.ndim != 2 or not np.allclose(votes.sum(1), 5):
        raise ValueError("Expected five votes per album.")
    x, restore, penalty = _prepare(design, votes, 6400, 0.056, 1.0e-7)

    def objective(a: np.ndarray) -> tuple[float, np.ndarray]:
        value, gradient = loss((x @ a).reshape(votes.shape), votes)
        reg = penalty @ a
        return float(value + 0.5 * a @ reg), x.T @ gradient.ravel() + reg

    result = minimize(
        objective,
        np.zeros(x.shape[1]),
        method="L-BFGS-B",
        jac=True,
        options={"ftol": 1.0e-11, "maxiter": 160},
    )
    if not result.success:
        raise ValueError(result.message)
    return restore @ result.x


def stages(design: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """Fit all five study targets and return the three used by the frozen order.

    The columns are support for five, ten and thirty, the original pair of
    editors' ten, then squared support for ten. Consumes the supplied design.
    """
    if targets.ndim != 3 or targets.shape[2] != 5:
        raise ValueError("Expected five support estimates per photograph.")
    y = targets.reshape(-1, 5).astype(float)
    means = y.mean(0) if len(y) else np.zeros(5)
    if not np.all((0 < means) & (means < 1)):
        raise ValueError("Each target needs both selected and unselected photographs.")
    x, restore, penalty = _prepare(design, targets, 1600, 0.09, 1.0e-5)
    k = x.shape[1]
    offset = np.log(means / (1 - means))
    mass = np.sqrt(0.12 * len(y))

    def objective(a: np.ndarray) -> tuple[float, np.ndarray]:
        w = a.reshape(k + 1, 5)
        pred = x @ w[:k] + offset + w[k] / mass
        diff = expit(pred) - y
        reg = penalty @ w[:k]
        value = (np.logaddexp(pred, 0.0) - y * pred).sum() + 0.5 * np.sum(w[:k] * reg)
        return float(value), np.vstack([x.T @ diff + reg, diff.sum(0) / mass]).ravel()

    result = minimize(
        objective,
        np.zeros((k + 1) * 5),
        method="L-BFGS-B",
        jac=True,
        options={"ftol": 1.0e-9, "maxiter": 175, "maxls": 40},
    )
    if not result.success:
        raise ValueError(result.message)
    return restore @ result.x.reshape(k + 1, 5)[:k, [0, 1, 3]]
