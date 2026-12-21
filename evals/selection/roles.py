"""Likelihood of unordered, fixed-size edits with two roles. See ROLES.md."""

from typing import NamedTuple

import numpy as np


class Distribution(NamedTuple):
    log_weight: np.ndarray
    first: np.ndarray
    second: np.ndarray


def distribution(q: np.ndarray, h: np.ndarray, a: int, b: int) -> Distribution:
    """Sum assignments and differentiate by reversing the coefficient recurrence.

    Rows are trips, columns are photos. The two probabilities are disjoint.
    At a zero quota this reduces to ordinary fixed-size sampling.
    """
    if (
        q.ndim != 2
        or h.shape != q.shape
        or min(q.shape) < 1
        or min(a, b) < 0
        or not 1 <= a + b <= q.shape[1]
        or not np.isfinite(q).all()
        or not np.isfinite(h).all()
    ):
        raise ValueError("Expected finite scores and feasible quotas for both roles.")
    rows, photos = q.shape
    # Subtract a separate constant from each role. Every assignment contains
    # the same number of occurrences of each, so marginals do not change.
    logits = np.array((q + h, q - h), dtype=float).transpose(0, 2, 1)
    shift = logits.max(axis=1)
    left, right = np.exp(logits - shift[:, None, :])
    prefix = np.zeros((photos + 1, a + 1, b + 1, rows))
    prefix[0, 0, 0] = 1.0
    for i in range(photos):
        old = prefix[i]
        new = prefix[i + 1]
        new[:] = old
        new[1:] += left[i] * old[:-1]
        new[:, 1:] += right[i] * old[:, :-1]
    total = prefix[-1, a, b]
    if not ((total > 0) & np.isfinite(total)).all():
        raise ValueError("Could not normalize the assignment weights.")

    p, r = np.empty((2, photos, rows))
    back = np.zeros_like(prefix[0])
    back[a, b] = 1.0
    for i in reversed(range(photos)):
        d1 = left[i] * back[1:]
        d2 = right[i] * back[:, 1:]
        p[i] = np.einsum("ijk,ijk->k", d1, prefix[i, :-1])
        r[i] = np.einsum("ijk,ijk->k", d2, prefix[i, :, :-1])
        back[:-1] += d1
        back[:, :-1] += d2

    z = np.log(total) + a * shift[0] + b * shift[1]
    return Distribution(z, (p / total).T, (r / total).T)


def loss(
    q: np.ndarray, h: np.ndarray, edits: np.ndarray, a: int, b: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Mean negative log likelihood per trip and gradients for q and h.

    Edits have shape (trips, editors, a + b) with zero-based photo indices.
    Integrate over which role each chosen photo fills, including at training.
    """
    if (
        edits.ndim != 3
        or edits.shape[0] != len(q)
        or not edits.shape[1]
        or edits.shape[2] != a + b
        or not np.issubdtype(edits.dtype, np.integer)
        or np.any(edits < 0)
        or np.any(edits >= q.shape[1])
        or np.any(np.diff(np.sort(edits, axis=-1), axis=-1) == 0)
    ):
        raise ValueError("Expected complete edits with distinct photo indices.")

    all_frames = distribution(q, h, a, b)
    indices = np.arange(len(q))[:, None, None], edits
    size = len(q), edits.shape[1]
    # Given an observed set, every assignment has the same sum of q.
    roles = h[indices].reshape(-1, a + b)
    choices = distribution(np.zeros_like(roles), roles, a, b)
    numerator = choices.log_weight.reshape(size) + q[indices].sum(-1)
    error = all_frames.log_weight - numerator.mean(axis=1)
    dq = all_frames.first + all_frames.second
    dh = all_frames.first - all_frames.second
    sign = (choices.first - choices.second).reshape(edits.shape)
    np.subtract.at(dq, indices, 1.0 / size[1])
    np.subtract.at(dh, indices, sign / size[1])
    return error, dq, dh
