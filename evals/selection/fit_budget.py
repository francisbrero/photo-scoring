"""Experimental objectives for the training folds in BUDGET.md."""

from collections.abc import Callable

import mlx.core as mx


def inclusion(scores: mx.array, slots: int, temperature: float = 0.6) -> mx.array:
    """Assign fractional slots per trip, differentiating through the shared cutoff."""
    if scores.ndim != 2 or not 0 < slots < scores.shape[1] or temperature <= 0:
        raise ValueError(
            "Expected trip scores, a strict subset and positive temperature."
        )
    if slots > scores.shape[1] // 2:
        # Sum the smaller tail when almost every frame will be shown.
        return 1 - inclusion(-scores, scores.shape[1] - slots, temperature)
    fixed = mx.stop_gradient(scores)
    low = mx.min(fixed, axis=1, keepdims=True) - 16 * temperature
    high = mx.max(fixed, axis=1, keepdims=True) + 16 * temperature
    for _ in range(25):
        mid = (low + high) * 0.5
        p = mx.sigmoid((fixed - mid) / temperature)
        too_many = mx.sum(p, axis=1, keepdims=True) > slots
        low = mx.where(too_many, mid, low)
        high = mx.where(too_many, high, mid)
    cutoff = (low + high) * 0.5
    p = mx.sigmoid((fixed - cutoff) / temperature)
    # Implicit differentiation of sum(p) == slots. The correction has zero
    # value and supplies the derivative that bisection alone cannot recover.
    slope = p * (1 - p)
    total = mx.maximum(mx.sum(slope, axis=1, keepdims=True), 1e-12)
    cutoff = cutoff + mx.sum(slope * (scores - fixed), axis=1, keepdims=True) / total
    return mx.sigmoid((scores - cutoff) / temperature)


def objective(name: str) -> Callable[[mx.array, mx.array], mx.array]:
    """Extra loss for each prespecified comparison. Original losses stay active."""
    if name not in ("album", "five", "ten", "joint", "both"):
        raise ValueError(f"Unknown budget experiment {name!r}.")

    def loss(logits: mx.array, votes: mx.array) -> mx.array:
        if name == "album":
            costs = mx.logsumexp(logits, axis=1, keepdims=True) - logits
            weights = mx.array([0.32, 0.42, 0.26])
            return 0.5 * mx.mean(mx.sum(costs * votes * weights, axis=2))
        cost = mx.array(0.0)
        if name in ("five", "both"):
            found = inclusion(logits[:, :, 0], 5) * votes[:, :, 0]
            cost = cost - mx.mean(found)
        if name in ("ten", "joint", "both"):
            score = logits[:, :, 1] if name == "ten" else mx.mean(logits, axis=2)
            cost = cost - mx.mean(inclusion(score, 30) * votes[:, :, 1])
        return cost

    return loss
