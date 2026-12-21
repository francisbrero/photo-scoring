"""Likelihood and exact review probabilities for a fixed-size edit.

See SET-PROBABILITY.md. Photos are indexed from zero. The normalizer is the
sum of all principal minors of the requested size. Computing it from the
eigenvalues avoids enumerating the possible edits.
"""

from typing import NamedTuple

import numpy as np


class Distribution(NamedTuple):
    matrix: np.ndarray
    normalizer: np.ndarray
    inclusion: np.ndarray
    log_gradient: np.ndarray
    size: int


def _coefficients(values: np.ndarray, degree: int) -> np.ndarray:
    """Coefficients of the product of (1 + value * x), including every prefix."""
    n = values.shape[-1]
    result = np.zeros((*values.shape, degree + 1))
    result[..., 0] = 1
    result[..., 0, 1] = values[..., 0]
    for j in range(1, n):
        prev = result[..., j - 1, :]
        result[..., j, 1:] = prev[..., 1:] + values[..., j, None] * prev[..., :-1]
    return result


def _polynomial(values: np.ndarray, degree: int) -> tuple[np.ndarray, np.ndarray]:
    """Elementary symmetric polynomial and derivatives, including at ties.

    The partial derivative omits one factor. Sum products of the coefficients
    before and after the omission. All contributions are nonnegative.
    """
    if degree == 0:
        return np.ones(values.shape[:-1]), np.zeros_like(values)
    left = _coefficients(values, degree)
    value = left[..., -1, degree]
    if degree == 1:
        return value, np.ones_like(values)
    right = _coefficients(values[..., ::-1], degree - 1)[..., ::-1, :]
    grad = np.empty_like(values)
    grad[..., 0] = right[..., 1, degree - 1]
    grad[..., -1] = left[..., -2, degree - 1]
    grad[..., 1:-1] = np.einsum(
        "...ij,...ij->...i", left[..., :-2, :degree], right[..., 2:, ::-1]
    )
    return value, grad


def mixture(bases: np.ndarray, parameters: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The first basis is identity and the first parameter scales the scores."""
    if (
        bases.ndim != 4
        or parameters.ndim != 1
        or bases.shape[1] != len(parameters)
        or not len(parameters)
    ):
        raise ValueError("Expected a score coefficient and one logit per extra matrix.")
    logits = parameters.copy().astype(float)
    logits[0] = 0
    p = np.exp(logits - logits.max())
    p /= p.sum()
    s = np.einsum("r,brij->bij", 0.999 * p, bases, dtype=float)
    s += 0.001 * bases[:, 0]
    return s, p


def distribution(matrix: np.ndarray, size: int) -> Distribution:
    """Accept an (n,n) similarity-weighted matrix or a batch of them."""
    m = np.asarray(matrix, dtype=float)
    if (
        m.ndim < 2
        or m.shape[-1] != m.shape[-2]
        or type(size) is not int
        or not 1 <= size <= m.shape[-1]
    ):
        raise ValueError("Expected a square matrix and a valid edit size.")
    if not np.isfinite(m).all() or not np.allclose(
        m, m.swapaxes(-1, -2), rtol=0.0, atol=1.0e-10
    ):
        raise ValueError("Expected a finite symmetric matrix.")
    values, vectors = np.linalg.eigh(m)
    if np.any(values[..., 0] < -1.0e-10 * np.maximum(1.0, values[..., -1])):
        raise ValueError("A set model needs a positive semidefinite matrix.")
    np.maximum(values, 0.0, out=values)
    total, e = _polynomial(values, size)
    if not (np.isfinite(total) & (total > 0)).all():
        raise ValueError("The chosen size has no finite positive normalizer.")
    slopes = e / total[..., None]
    inclusion = np.einsum("...ij,...j->...i", vectors**2, values * slopes)
    deriv = (vectors * slopes[..., None, :]) @ vectors.swapaxes(-1, -2)
    return Distribution(m, total, inclusion, deriv, size)


def likelihood(
    parameters: np.ndarray, scores: np.ndarray, bases: np.ndarray, edits: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Unpenalized negative log likelihood and its gradient for each trip.

    Scores have shape (trips, photos). Each row of edits has two independent
    sets for that trip. No ordering within a set enters its probability.
    """
    m, p = mixture(bases, parameters)
    if scores.ndim != 2 or m.shape != (len(scores), scores.shape[1], scores.shape[1]):
        raise ValueError("Incompatible scores and similarity matrices.")
    if (
        edits.ndim != 3
        or edits.shape[:2] != (len(scores), 2)
        or edits.shape[-1] < 1
        or edits.dtype.kind not in "iu"
    ):
        raise ValueError("Supply two complete edits of the same size per trip.")
    if np.any((edits < 0) | (edits >= scores.shape[1])) or np.any(
        np.diff(np.sort(edits), axis=-1) == 0
    ):
        raise ValueError("Each edit must contain distinct photo numbers in range.")
    batch = np.arange(len(m))
    q = scores - scores.mean(axis=1, keepdims=True)
    scale = np.exp(0.5 * parameters[0] * q)
    outer = scale[:, :, None] * scale[:, None, :]
    law = distribution(m * outer, edits.shape[-1])
    where = (batch[:, None, None, None], edits[..., None], edits[..., None, :])
    observed = m[where]
    sign, logdet = np.linalg.slogdet(observed)
    if not np.all(sign == 1):
        raise ValueError("Observed edits must have positive likelihood.")
    observed_score = q[batch[:, None, None], edits].sum((1, 2))
    loss = 2 * np.log(law.normalizer) - parameters[0] * observed_score - logdet.sum(1)
    grad = np.empty((len(m), len(p)))
    grad[:, 0] = 2 * np.sum(q * law.inclusion, axis=1) - observed_score
    if len(p) > 1:
        diff = 2 * outer * law.log_gradient
        # The two edits may share some or all photographs.
        np.add.at(diff, where, -np.linalg.inv(observed))
        component = np.einsum("bij,brij->br", diff, bases)
        grad[:, 1:] = (
            0.999 * p[None, 1:] * (component[:, 1:] - (component @ p)[:, None])
        )
    return loss, grad


def _review(law: Distribution, review: np.ndarray) -> np.ndarray:
    if law.matrix.ndim != 2:
        raise ValueError("Compare review sets one trip at a time.")
    idx = np.asarray(review)
    if (
        idx.ndim != 1
        or idx.dtype.kind not in "iu"
        or len(idx) < law.size
        or law.size < 2
    ):
        raise ValueError("The review must hold the full edit of at least two photos.")
    if np.any((idx < 0) | (idx >= len(law.matrix))) or len(np.unique(idx)) != len(idx):
        raise ValueError("Use distinct review indices in range.")
    return np.sort(idx)


def chance(law: Distribution, review: np.ndarray) -> float:
    """Probability that at most one photo in a random edit is outside review."""
    take = _review(law, review)
    others = np.setdiff1d(np.arange(len(law.matrix)), take)
    if len(others) <= 1:
        return 1.0
    m = law.matrix
    inside, v = np.linalg.eigh(m[np.ix_(take, take)])
    inside = np.maximum(inside, 0.0)
    # For one outside image, expand its row and column in the eigenbasis
    # of the inside block. For zero outside images only e_k is needed.
    total = _coefficients(inside, law.size)[-1, -1]
    val, grad = _polynomial(inside, law.size - 1)
    cross = v.T @ m[np.ix_(take, others)]
    exactly_one = val * m[others, others].sum() - grad @ (cross**2).sum(1)
    return float((total + exactly_one) / law.normalizer)


def _gain(law: Distribution, kept: np.ndarray, outside: np.ndarray) -> np.ndarray:
    """Gain from adding each outside candidate to a nearly complete review.

    New successes have k-2 choices inside and exactly two outside, one of
    them the added candidate. Diagonalize the inside block. For each pair
    the weights of these events are the constant, linear and quadratic terms
    of a two-by-two determinant, summed over all inside subsets of size k-2.
    """
    m = law.matrix
    sub = m[kept[:, :, None], kept[:, None, :]]
    eig, vec = np.linalg.eigh(sub)
    eig = np.maximum(eig, 0.0)
    c = m[outside[:, :, None], outside[:, None, :]]
    b = vec.swapaxes(1, 2) @ m[kept[:, :, None], outside[:, None, :]]
    diagonal = c.diagonal(axis1=1, axis2=2)
    trace = diagonal.sum(1)
    degree = law.size - 2
    val, first = _polynomial(eig, degree)
    gain = (diagonal * trace[:, None] - (c * c).sum(2)) * val[:, None]
    if degree >= 1:
        sq = b * b
        linear = diagonal[:, None, :] * sq.sum(2, keepdims=True)
        linear += sq * trace[:, None, None] - 2 * b * (b @ c)
        gain -= np.einsum("bi,bij->bj", first, linear)
    if degree >= 2:
        # The mixed derivative excludes two different eigenvalues.
        a = np.arange(eig.shape[1])
        omit = np.broadcast_to(eig[:, None, :], sub.shape).copy()
        omit[:, a, a] = 0
        second = _polynomial(omit, degree - 1)[1]
        second[:, a, a] = 0
        left = second @ sq.sum(2, keepdims=True)
        right = (second * (b @ b.swapaxes(1, 2))) @ b
        gain += (sq * left - b * right).sum(1)
    return gain / law.normalizer


def exchanges(
    law: Distribution, review: np.ndarray, locked: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """All changes in probability, rows outgoing and columns incoming."""
    idx = _review(law, review)
    fixed = np.asarray(locked)
    if (
        fixed.ndim != 1
        or (fixed.size and fixed.dtype.kind not in "iu")
        or len(np.unique(fixed)) != len(fixed)
        or not np.isin(fixed, idx).all()
    ):
        raise ValueError("Locked photos must be a subset of the review.")
    outgoing = idx[~np.isin(idx, fixed)]
    incoming = np.setdiff1d(np.arange(len(law.matrix)), idx)
    if not len(outgoing) or not len(incoming):
        return outgoing, incoming, np.zeros((len(outgoing), len(incoming)))
    held = np.stack([idx[idx != i] for i in outgoing])
    pool = np.column_stack(
        [outgoing, np.broadcast_to(incoming, (len(held), len(incoming)))]
    )
    gain = _gain(law, held, pool)
    return outgoing, incoming, gain[:, 1:] - gain[:, [0]]


def improve(
    law: Distribution, review: np.ndarray, locked: np.ndarray, steps: int = 15
) -> tuple[np.ndarray, list[tuple[int, int, float]]]:
    """Make at most the specified number of strictly improving single exchanges."""
    if type(steps) is not int or steps < 0:
        raise ValueError("Expected a nonnegative number of swaps.")
    idx = _review(law, review)
    moves = []
    for _ in range(steps):
        outgoing, incoming, deltas = exchanges(law, idx, locked)
        if not deltas.size or deltas.max() <= 1.0e-10:
            break
        # Treat floating-point differences below 1e-13 as ties.
        i, j = np.unravel_index(
            np.argmax(deltas >= deltas.max() - 1.0e-13), deltas.shape
        )
        moves.append((int(outgoing[i]), int(incoming[j]), float(deltas[i, j])))
        idx[idx == outgoing[i]] = incoming[j]
    return np.sort(idx), moves
