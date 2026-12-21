"""Model an unordered edit by splitting a known total down a visual tree.

An unadjusted split uses the two children's elementary symmetric polynomials.
The factors telescope to the product of the selected strengths divided by the
root polynomial. Learning a local adjustment lets a scene's first and later
places depend on its content and on the alternatives in the other branch.
Only fitting and retrospective likelihood evaluation observe branch counts.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
from scipy.cluster.hierarchy import linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform
from scipy.special import gammaln


@dataclass(frozen=True)
class Tree:
    """Leaf indices are 0..n-1. Row i of children creates node n+i."""

    children: np.ndarray
    members: np.ndarray
    sizes: np.ndarray
    log_esp: np.ndarray
    log_combinations: np.ndarray
    top_sum: np.ndarray
    first: np.ndarray
    extra: np.ndarray

    @property
    def n(self) -> int:
        return self.members.shape[1]

    @property
    def k(self) -> int:
        return self.log_esp.shape[1] - 1


class Rows(NamedTuple):
    """Flat alternatives with one start and one absolute chosen index per split."""

    features: np.ndarray
    baseline: np.ndarray
    start: np.ndarray
    chosen: np.ndarray


@dataclass(frozen=True)
class Model:
    parameters: np.ndarray
    mean: np.ndarray
    scale: np.ndarray
    hidden: int
    iterations: int
    converged: bool


def _hierarchy(similarity: np.ndarray, order: np.ndarray) -> np.ndarray:
    if len(order) == 1:
        return np.empty((0, 2), dtype=np.intp)
    distance = 1 - similarity[np.ix_(order, order)]
    merges = linkage(squareform(distance, checks=False), method="average")
    children = merges[:, :2].astype(np.intp)
    leaves = children < len(order)
    children[leaves] = order[children[leaves]]
    return children


def build(
    log_strength: np.ndarray,
    similarity: np.ndarray,
    k: int = 10,
    *,
    hints: np.ndarray | None = None,
    tie_break: np.ndarray | None = None,
) -> Tree:
    """Build from images alone. Supply a canonical key to resolve exact ties.

    By default the input is already in canonical order. Hints are optional
    per-frame measurements. A common shift of log strength cancels at every
    split, so use album-centered strengths throughout.
    """
    strength = np.asarray(log_strength, dtype=float)
    sim = np.asarray(similarity, dtype=float)
    if strength.ndim != 1 or not np.isfinite(strength).all():
        raise ValueError("Expected finite log strengths, one per photo.")
    n = len(strength)
    if type(k) is not int or not 1 <= k <= n:
        raise ValueError("An edit needs between one and n photos.")
    if (
        sim.shape != (n, n)
        or not np.isfinite(sim).all()
        or np.abs(sim).max() > 1.00001
        or not np.allclose(sim, sim.T, atol=1e-7, rtol=1e-6)
    ):
        raise ValueError("Expected a finite symmetric matrix of cosines.")
    sim = np.clip((sim + sim.T) * 0.5, -1, 1)
    np.fill_diagonal(sim, 1)
    order = np.arange(n)
    if tie_break is not None:
        keys = np.asarray(tie_break)
        if (
            keys.shape != (n,)
            or keys.dtype.kind not in "iufUS"
            or (keys.dtype.kind == "f" and not np.isfinite(keys).all())
            or len(np.unique(keys)) != n
        ):
            raise ValueError("Tie keys must give a unique canonical order.")
        order = np.argsort(keys)
    children = _hierarchy(sim, order)
    strength = strength - strength.mean()

    # Upward pass. Node v, column j holds log e_j(exp(strength[v])).
    count = 2 * n - 1
    members = np.eye(count, n, dtype=bool)
    sibling = np.arange(count)
    log_esp = np.full((count, k + 1), -np.inf)
    log_esp[:n, 0] = 0
    log_esp[:n, 1] = strength
    degree = np.arange(k + 1)
    complement = degree[:, None] - degree[None, :]
    valid = complement >= 0
    for v, (left, right) in enumerate(children, n):
        members[v] = members[left] | members[right]
        sibling[left], sibling[right] = right, left
        terms = log_esp[left] + log_esp[right, complement]
        log_esp[v] = np.logaddexp.reduce(terms, axis=1, where=valid)

    sizes = members.sum(axis=1)
    log_combinations = (
        gammaln(sizes[:, None] + 1)
        - gammaln(degree + 1)
        - gammaln(sizes[:, None] - degree + 1)
    )
    scores = np.where(members, strength, -np.inf)
    strongest = np.sort(scores, axis=1)[:, ::-1]
    top_sum = np.zeros_like(log_esp)
    top_sum[:, 1:] = np.cumsum(strongest[:, :k], axis=1)
    gap = strongest[:, 0] - strongest[:, min(1, n - 1)]
    gap[sizes == 1] = 0
    peak = order[scores[:, order].argmax(axis=1)]
    weights = members / sizes[:, None]
    means = weights @ strength
    spread = np.sqrt(np.sum(weights * (strength - means[:, None]) ** 2, axis=1))
    affinity = weights @ sim
    self_affinity = np.sum(affinity * members, axis=1)
    peak_affinity = affinity[np.arange(count), peak] * sizes
    cross = np.sum(affinity * weights[sibling], axis=1)

    def excluding_self(total: np.ndarray) -> np.ndarray:
        return np.where(sizes == 1, 1, (total - 1) / np.maximum(sizes - 1, 1))

    first = extra = np.column_stack(
        [
            np.log(sizes),
            excluding_self(self_affinity),
            1 - cross,
            means,
            spread,
            strongest[:, 0],
            gap,
            log_esp[:, 1] - np.log(sizes),
            excluding_self(peak_affinity),
            affinity[sibling, peak],
        ]
    )
    if hints is not None:
        h = np.asarray(hints, dtype=float)
        if h.ndim != 2 or len(h) != n or not np.isfinite(h).all():
            raise ValueError("Expected finite per-photo hint columns.")
        h = np.clip((h - h.mean(0)) / np.maximum(h.std(0), 1e-6), -4, 4)
        first = np.column_stack([first, np.exp(scores - log_esp[:, 1:2]) @ h])
        extra = np.column_stack([extra, weights @ h])
    return Tree(
        children, members, sizes, log_esp, log_combinations, top_sum, first, extra
    )


def _features(
    tree: Tree, node: np.ndarray, slots: np.ndarray, load: np.ndarray
) -> np.ndarray:
    """Child's contribution when it gets exactly slots photos."""
    first = (slots > 0).astype(float)
    extra = slots - first
    pairs = slots * (slots - 1) * 0.5
    top = tree.top_sum[node, slots]
    return np.column_stack(
        [
            first[:, None] * tree.first[node],
            extra[:, None] * tree.extra[node],
            first,
            pairs,
            pairs / tree.sizes[node],
            tree.log_combinations[node, slots],
            tree.log_esp[node, slots],
            top,
            load * first,
            load * top,
        ]
    )


def _alternatives(
    tree: Tree, node: np.ndarray, total: np.ndarray
) -> tuple[Rows, np.ndarray, np.ndarray]:
    """Enumerate only feasible splits. Chosen initially points to the first one."""
    left, right = tree.children[node].T
    low = np.maximum(0, total - tree.sizes[right])
    high = np.minimum(total, tree.sizes[left])
    length = high - low + 1
    start = length.cumsum() - length
    group = np.repeat(np.arange(len(node)), length)
    a = np.arange(len(group)) - start[group] + low[group]
    b = total[group] - a
    load = (total / tree.sizes[tree.n + node])[group]
    left, right = left[group], right[group]
    baseline = tree.log_esp[left, a] + tree.log_esp[right, b]
    x = _features(tree, left, a, load)
    x += _features(tree, right, b, load)
    # Remove constants shared by every outcome of the same split.
    x -= (np.add.reduceat(x, start, axis=0) / length[:, None])[group]
    return Rows(x, baseline, start, start), group, a


def _observations(tree: Tree, edits: np.ndarray) -> tuple[Rows, np.ndarray]:
    selected = np.asarray(edits)
    if (
        selected.ndim != 2
        or selected.shape[1] != tree.k
        or len(selected) == 0
        or selected.dtype.kind not in "iu"
        or np.any((selected < 0) | (selected >= tree.n))
        or np.any(np.diff(np.sort(selected, axis=1), axis=1) == 0)
    ):
        raise ValueError("Supply complete edits of distinct zero-based indices.")
    counts = tree.members[:, selected].sum(axis=2).T
    ballot, node = np.nonzero(counts[:, tree.n :])
    data, _, left = _alternatives(tree, node, counts[ballot, tree.n + node])
    actual = counts[ballot, tree.children[node, 0]]
    return data._replace(chosen=data.start + actual - left[data.start]), ballot


def rows(tree: Tree, edits: np.ndarray) -> Rows:
    """One conditional choice per occupied internal node per unordered edit."""
    return _observations(tree, edits)[0]


def stack(batches: Iterable[Rows]) -> Rows:
    """Join trips for fitting, preserving each split's feasible alternatives."""
    parts = list(batches)
    if not parts:
        raise ValueError("Expected training trips.")
    shifts = np.cumsum([0] + [len(p.baseline) for p in parts[:-1]])
    return Rows(
        np.concatenate([p.features for p in parts]),
        np.concatenate([p.baseline for p in parts]),
        np.concatenate([p.start + s for p, s in zip(parts, shifts, strict=True)]),
        np.concatenate([p.chosen + s for p, s in zip(parts, shifts, strict=True)]),
    )


def _groups(data: Rows) -> np.ndarray:
    length = np.diff(data.start, append=len(data.baseline))
    return np.repeat(np.arange(len(length)), length)


def _scores(
    x: np.ndarray, parameters: np.ndarray, hidden: int
) -> tuple[np.ndarray, np.ndarray | None]:
    """Linear readout, optionally with a shared one-hidden-layer residual."""
    d = x.shape[1]
    linear = x @ parameters[:d]
    if not hidden:
        return linear, None
    w = parameters[d : -2 * hidden].reshape(d, hidden)
    bias, output = parameters[-2 * hidden :].reshape(2, hidden)
    activated = np.tanh(x @ w + bias)
    return linear + activated @ output, activated


def _log_softmax(
    logits: np.ndarray, start: np.ndarray, group: np.ndarray
) -> np.ndarray:
    z = logits - np.maximum.reduceat(logits, start)[group]
    return z - np.log(np.add.reduceat(np.exp(z), start))[group]


def _objective(
    parameters: np.ndarray, data: Rows, group: np.ndarray, penalty: float, hidden: int
) -> tuple[float, np.ndarray]:
    """Summed negative log likelihood with L2 regularization of all parameters."""
    x = data.features
    scores, active = _scores(x, parameters, hidden)
    logp = _log_softmax(data.baseline + scores, data.start, group)
    loss = -logp[data.chosen].sum() + 0.5 * penalty * (parameters @ parameters)
    error = np.exp(logp)
    error[data.chosen] -= 1
    gradient = x.T @ error
    if active is not None:
        output = parameters[-hidden:]
        delta = (1 - active**2) * error[:, None] * output
        gradient = np.concatenate(
            [gradient, (x.T @ delta).ravel(), delta.sum(0), active.T @ error]
        )
    return float(loss), gradient + penalty * parameters


def fit(
    batch: Rows,
    penalty: float = 100.0,
    *,
    hidden: int = 0,
    seed: int = 12,
    maxiter: int = 160,
) -> Model:
    """Fit on occupied splits only. hidden=0 is the convex linear fit.

    Standardization uses all feasible alternatives in the training rows.
    The scale floor keeps nearly constant measurements from dominating. A
    hidden model starts with zero output and random input weights, so both
    fits start at the identical unadjusted likelihood.
    """
    if (
        not np.isfinite(penalty)
        or penalty < 0
        or type(hidden) is not int
        or hidden < 0
        or type(maxiter) is not int
        or maxiter < 1
        or not len(batch.start)
        or not np.isfinite(batch.features).all()
        or not np.isfinite(batch.baseline).all()
    ):
        raise ValueError("Invalid training rows or optimizer settings.")
    mean = batch.features.mean(0)
    x = batch.features - mean
    scale = np.maximum(np.sqrt(np.einsum("ij,ij->j", x, x) / len(x)), 0.1)
    x /= scale
    data = batch._replace(features=x)
    d = len(mean)
    initial = np.zeros(d + (d + 2) * hidden)
    if hidden:
        rng = np.random.default_rng(seed)
        initial[d : d + d * hidden] = rng.normal(0, 0.35 / np.sqrt(d), d * hidden)
    result = minimize(
        _objective,
        initial,
        args=(data, _groups(data), penalty, hidden),
        method="L-BFGS-B",
        jac=True,
        options={"maxiter": maxiter, "ftol": 1e-10, "maxcor": 20},
    )
    if not np.isfinite(result.fun) or not np.isfinite(result.x).all():
        raise FloatingPointError("Nonfinite split fit.")
    return Model(result.x, mean, scale, hidden, result.nit, bool(result.success))


def _predict(data: Rows, group: np.ndarray, model: Model | None) -> np.ndarray:
    logits = data.baseline
    if model is not None:
        if data.features.shape[1] != len(model.mean):
            raise ValueError("The fitted model uses different hint columns.")
        x = (data.features - model.mean) / model.scale
        correction, _ = _scores(x, model.parameters, model.hidden)
        logits = logits + correction
    return _log_softmax(logits, data.start, group)


def log_probability(
    tree: Tree, edits: np.ndarray, model: Model | None = None
) -> np.ndarray:
    """Retrospective log likelihood of each observed edit, in natural units."""
    data, ballot = _observations(tree, edits)
    logp = _predict(data, _groups(data), model)
    return np.bincount(ballot, weights=logp[data.chosen], minlength=len(edits))


def conditionals(tree: Tree, model: Model | None = None) -> np.ndarray:
    """Return P(left=a | parent=c) at [node-n,c,a]. Impossible rows are zero."""
    n, k = tree.n, tree.k
    result = np.zeros((n - 1, k + 1, k + 1))
    result[:, 0, 0] = 1
    node, total = np.nonzero(np.arange(1, k + 1) <= tree.sizes[n:, None])
    total += 1
    data, group, a = _alternatives(tree, node, total)
    result[node[group], total[group], a] = np.exp(_predict(data, group, model))
    return result


def marginals(tree: Tree, model: Model | None = None) -> np.ndarray:
    """Propagate every count from the fixed root total to individual photos."""
    n, k = tree.n, tree.k
    table = conditionals(tree, model)
    mass = np.zeros((2 * n - 1, k + 1))
    mass[-1, k] = 1
    total, a = np.tril_indices(k + 1)
    for i in range(n - 2, -1, -1):
        left, right = tree.children[i]
        joint = mass[n + i, :, None] * table[i]
        mass[left] = joint.sum(0)
        mass[right] = np.bincount(total - a, weights=joint[total, a], minlength=k + 1)
    return mass[:n, 1]
