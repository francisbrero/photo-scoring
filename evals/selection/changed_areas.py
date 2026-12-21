"""Identify changed regions of otherwise similar frames. See CHANGED-AREAS.md."""

from dataclasses import dataclass
import numpy as np

RULES = ("assigned", "position", "closest")
NAMES = ("area", "difference", "contrast")


def assignment(cosines: np.ndarray) -> np.ndarray:
    """One row-to-column permutation per pair of equally divided images."""
    from scipy.optimize import linear_sum_assignment

    v = np.asarray(cosines, dtype=np.float64)
    if (
        v.ndim != 3
        or not v.size
        or v.shape[1] != v.shape[2]
        or not np.isfinite(v).all()
    ):
        raise ValueError("Expected finite square similarity matrices.")
    return np.stack([linear_sum_assignment(c, maximize=True)[1] for c in v])


def similarities(cells: np.ndarray) -> np.ndarray:
    """All cosines of album-centered areas, ordered by frame and then cell."""
    x = np.array(cells, dtype=np.float64, copy=True)
    if x.ndim != 3 or not x.size or not np.isfinite(x).all():
        raise ValueError("Expected a finite nonempty stack of spatial vectors.")
    n, m, d = x.shape
    x = x.reshape(-1, d)
    x -= x.mean(axis=0)
    x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-10)
    return (x @ x.T).reshape(n, m, n, m).transpose(0, 2, 1, 3)


@dataclass(frozen=True)
class Matches:
    neighbors: np.ndarray
    pair_scores: np.ndarray
    permutations: np.ndarray
    cosines: np.ndarray


def match(values: np.ndarray, count: int = 4) -> Matches:
    """Use a single assignment and its inverse, even if several optima exist."""
    c = np.asarray(values, dtype=np.float64)
    if (
        c.ndim != 4
        or not c.size
        or c.shape[0] != c.shape[1]
        or c.shape[2] != c.shape[3]
        or not np.isfinite(c).all()
    ):
        raise ValueError(
            "Expected similarities between equal cell grids of all photos."
        )
    n, _, m, _ = c.shape
    if not 1 <= count < n:
        raise ValueError("Specify a positive number of other photos.")
    if not np.array_equal(c, c.transpose(1, 0, 3, 2)):
        raise ValueError("Opposite comparisons must be transposes of one another.")
    a, b = np.triu_indices(n, 1)
    pairs = c[a, b]
    selected = assignment(pairs)
    strength = np.take_along_axis(pairs, selected[..., None], axis=-1).mean(1)[:, 0]
    scores = np.full((n, n), -np.inf)
    scores[a, b] = scores[b, a] = strength
    neighbors = np.argsort(-scores, axis=1, kind="stable")[:, :count]
    perm = np.empty((n, n, m), dtype=int)
    perm[a, b] = selected
    perm[b, a] = np.argsort(selected, axis=1)
    rows = np.arange(n)[:, None]
    return Matches(neighbors, scores, perm[rows, neighbors], c[rows, neighbors])


def _softmax(x: np.ndarray) -> np.ndarray:
    w = np.exp((x - x.max(axis=-1, keepdims=True)) / 0.08)
    return w / w.sum(axis=-1, keepdims=True)


@dataclass(frozen=True)
class Alignment:
    partner: np.ndarray
    frame: np.ndarray
    area: np.ndarray


def align(pairs: Matches, rule: str) -> Alignment:
    """Choose matches on the same neighbors, then give most weight to changes."""
    if rule == "assigned":
        partner = pairs.permutations
    elif rule == "position":
        partner = np.broadcast_to(
            np.arange(pairs.cosines.shape[-1]), pairs.permutations.shape
        )
    elif rule == "closest":
        partner = pairs.cosines.argmax(axis=-1)
    else:
        raise ValueError("Unknown correspondence rule.")
    s = np.take_along_axis(pairs.cosines, partner[..., None], axis=-1)[..., 0]
    means = s.mean(axis=-1)
    return Alignment(partner, _softmax(means), _softmax(means[..., None] - s))


def summaries(
    cells: np.ndarray, neighbors: np.ndarray, weights: Alignment
) -> dict[str, np.ndarray]:
    """Accumulate the original and aligned vectors one neighbor at a time."""
    x = np.asarray(cells, dtype=np.float64)
    if x.ndim != 3 or not x.size or not np.isfinite(x).all():
        raise ValueError("Expected one finite cell grid per frame.")
    n, m, d = x.shape
    shape = neighbors.shape
    if (
        len(shape) != 2
        or shape[0] != n
        or not 1 <= shape[1] < n
        or neighbors.dtype.kind not in "iu"
        or neighbors.min() < 0
        or neighbors.max() >= n
        or (neighbors == np.arange(n)[:, None]).any()
        or weights.frame.shape != shape
        or weights.area.shape != (*shape, m)
        or weights.partner.shape != (*shape, m)
        or weights.partner.dtype.kind not in "iu"
        or weights.partner.min() < 0
        or weights.partner.max() >= m
    ):
        raise ValueError("Misaligned frame or cell indices.")
    for w in (weights.frame, weights.area):
        if not (w >= 0).all() or not np.allclose(w.sum(axis=-1), 1.0):
            raise ValueError("Expected normalized nonnegative weights.")
    focus = weights.area * weights.frame[..., None]
    own = np.einsum("ni,nid->nd", focus.sum(axis=1), x)
    diff = own.copy()
    mean = x.mean(axis=1)
    plain = mean.copy()
    for j in range(shape[1]):
        target = x[neighbors[:, j, None], weights.partner[:, j]]
        diff -= np.einsum("ni,nid->nd", focus[:, j], target)
        plain -= target.mean(axis=1) * weights.frame[:, j, None]
        del target
    return dict(
        mean=mean, plain=plain, area=own, difference=diff, contrast=diff - plain
    )
