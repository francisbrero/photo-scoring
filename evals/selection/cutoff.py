"""Train at a fixed review limit with one allowance for misses. See CUTOFF.md."""

from typing import NamedTuple

import numpy as np


class Choice(NamedTuple):
    loss: np.ndarray
    gradient: np.ndarray
    reference_count: np.ndarray
    competing_count: np.ndarray


def _standardize(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Normalize on the photo axis, separately for every trip and output."""
    scale = x.std(axis=1, keepdims=True)
    return (x - x.mean(axis=1, keepdims=True)) / np.maximum(scale, 1e-8), scale


def _backward(z: np.ndarray, scale: np.ndarray, gradient: np.ndarray) -> np.ndarray:
    centered = gradient - gradient.mean(axis=1, keepdims=True)
    along = z * (gradient * z).mean(axis=1, keepdims=True)
    return (centered - np.where(scale > 1e-8, along, 0)) / np.maximum(scale, 1e-8)


class Normalized(NamedTuple):
    scores: np.ndarray
    components: np.ndarray
    scale: np.ndarray
    component_scale: np.ndarray

    def backward(self, gradient: np.ndarray) -> np.ndarray:
        """Map one score derivative per photo back to all three logits."""
        if gradient.shape != self.scores.shape or not np.isfinite(gradient).all():
            raise ValueError("Expected a finite derivative for each photo.")
        g = _backward(self.scores, self.scale, gradient)
        return _backward(self.components, self.component_scale, g[:, :, None] / 3)


def normalize(logits: np.ndarray) -> Normalized:
    x = np.asarray(logits, dtype=np.float64)
    if x.ndim != 3 or x.shape[2] != 3 or not x.size or not np.isfinite(x).all():
        raise ValueError("Expected three finite outputs per image.")
    components, scales = _standardize(x)
    scores, scale = _standardize(components.mean(axis=2))
    return Normalized(scores, components, scale, scales)


def compare(
    scores: np.ndarray,
    selected: np.ndarray,
    *,
    fixed: np.ndarray | None = None,
    slots: int = 30,
    required: int = 9,
    margin: float = 0.20,
    event: bool = False,
) -> Choice:
    """Compare the best passing set and the most competitive penalized set.

    Each row represents one ballot with zero-based frame indices. Fixed photos
    contribute equally to both scores and do count against the review limit.
    The returned derivative is for the unscaled difference, per ballot.
    """
    x = np.asarray(scores, dtype=np.float64)
    y = np.asarray(selected)
    if x.ndim != 2 or y.ndim != 2 or not x.size or len(x) != len(y):
        raise ValueError("Expected one score vector per ballot.")
    batch, n = x.shape
    k = y.shape[1]
    if (
        type(slots) is not int
        or type(required) is not int
        or not 1 <= required <= k <= n
        or not required <= slots <= n
        or not np.isfinite(x).all()
        or not np.isfinite(margin)
        or margin < 0
        or not np.issubdtype(y.dtype, np.integer)
        or y.min() < 0
        or y.max() >= n
        or (np.diff(np.sort(y, axis=1), axis=1) == 0).any()
    ):
        raise ValueError("Invalid budget, scores or ballot.")
    if fixed is None:
        fixed = np.zeros_like(x, dtype=bool)
    fixed = np.asarray(fixed)
    if fixed.dtype != np.bool_ or fixed.shape != x.shape:
        raise ValueError("Expected a Boolean mask of fixed photos.")
    wanted = np.zeros_like(fixed)
    np.put_along_axis(wanted, y, True, axis=1)
    free = slots - fixed.sum(axis=1)
    already = (fixed & wanted).sum(axis=1)
    if (free < 0).any() or (free + already < required).any():
        raise ValueError("Not enough free slots for a passing set.")

    # For any allowed hit count, the two best prefixes solve the problem.
    # Masked entries score zero, but are never eligible for either prefix.
    def prefix(group: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        order = np.argsort(np.where(group, -x, np.inf), axis=1, kind="stable")
        values = np.take_along_axis(np.where(group, x, 0), order, axis=1)
        return np.pad(values.cumsum(axis=1), ((0, 0), (1, 0))), order

    positive, p = prefix(wanted & ~fixed)
    negative, q = prefix(~wanted & ~fixed)
    counts = np.arange(k, -1, -1)
    hits = counts - already[:, None]
    others = free[:, None] - hits
    allowed = (
        (hits >= 0)
        & (others >= 0)
        & (others <= (~wanted & ~fixed).sum(axis=1, keepdims=True))
    )
    b = np.arange(batch)
    rows = b[:, None]
    utility = positive[rows, hits.clip(0, n)] + negative[rows, others.clip(0, n)]
    utility[~allowed] = -np.inf
    reward = np.maximum(0, required - counts)
    if event:
        reward = reward > 0
    target = np.where(counts >= required, utility, -np.inf).argmax(axis=1)
    augmented = utility + margin * reward
    competitor = augmented.argmax(axis=1)
    loss = augmented[b, competitor] - utility[b, target]
    # Both sets include the same fixed photos. Only their differences matter.
    ranks = np.arange(n)
    gradient = np.zeros_like(x)
    for indices, length in ((p, hits), (q, others)):
        included = ranks < length[b, competitor, None]
        ideal = ranks < length[b, target, None]
        gradient[rows, indices] += included.astype(float) - ideal
    return Choice(loss, gradient, counts[target], counts[competitor])
