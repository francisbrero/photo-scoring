"""Control which photos compete in each half of a fixed 100-picture study album."""

import hashlib
from collections.abc import Sequence

import numpy as np


def halves(ids: Sequence[str], similarity: np.ndarray, rounds: int = 8) -> np.ndarray:
    """Return membership in the first half, by method, round and input position."""
    if len(ids) != 100 or len(set(ids)) != 100 or rounds < 1:
        raise ValueError("Expected 100 distinct file IDs and at least one round.")
    if (
        similarity.shape != (100, 100)
        or not np.isfinite(similarity).all()
        or not np.allclose(similarity, similarity.T)
    ):
        raise ValueError("Use finite symmetric similarities in input order.")
    order = np.argsort(ids)
    i, j = np.triu_indices(len(ids), 1)
    positions = np.argsort(-similarity[order[i], order[j]], kind="stable")
    pairs = []
    used = set()
    for index in positions:
        a, b = order[i[index]], order[j[index]]
        if a not in used and b not in used:
            pairs.append((a, b))
            used.update([a, b])
            if len(pairs) == 50:
                break
    output = np.zeros((3, rounds, 100), dtype=bool)
    by_pair = np.array(pairs)
    for step in range(rounds):
        shuffled = sorted(
            range(100),
            key=lambda p: hashlib.sha256(f"half-v1/{step}/{ids[p]}".encode()).digest(),
        )
        output[0, step, shuffled[:50]] = True
        ranks = np.argsort(shuffled)[by_pair]
        output[1, step, by_pair[np.arange(50), np.argmin(ranks, axis=1)]] = True
        output[2, step, by_pair[np.argsort(ranks.min(axis=1))[:25]].ravel()] = True
    return output


def combine(original: np.ndarray, values: np.ndarray, risk: float) -> np.ndarray:
    """Aggregate over rounds, then restore the mean and spread of the full album."""
    if values.ndim != original.ndim + 1 or values.shape[1:] != original.shape:
        raise ValueError("Use one row per round in the original order.")
    signal = values.mean(0) + risk * values.std(0)
    mean = signal.mean(axis=-1, keepdims=True)
    sd = signal.std(axis=-1, keepdims=True)
    scale = original.std(axis=-1, keepdims=True)
    return np.where(
        sd > 1.0e-8,
        original.mean(axis=-1, keepdims=True)
        + (signal - mean) * scale / np.maximum(sd, 1.0e-8),
        original,
    )
