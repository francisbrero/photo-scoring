"""Use other frames on the trip to predict a frame's saved measurements.

All calculations operate on numerical records. No encoders or image inputs.
See CROSS-VIEW.md for the separation between training and validation.
"""

import numpy as np

# SigLIP, Vision, two Qwen views, PE-Core, FGAesQ and four text comparisons.
GROUPS = ((0, 1, 5, 8), (2, 3, 4, 7), (0, 1, 2, 3, 4, 5))


def _standard(x: np.ndarray) -> np.ndarray:
    centered = x - x.mean(axis=0)
    return centered / np.maximum(centered.std(axis=0), 1e-7)


def kernels(similarity: np.ndarray) -> np.ndarray:
    """Center, remove negative eigenvalues from rounding, then equalize scale."""
    a = np.asarray(similarity, dtype=float)
    if (
        a.ndim != 3
        or a.shape[0] != 10
        or a.shape[1] != a.shape[2]
        or a.shape[1] < 2
        or not np.isfinite(a).all()
        or not np.allclose(a, a.transpose(0, 2, 1), atol=0.001)
    ):
        raise ValueError("Expected ten square similarity matrices from one trip.")
    a = (a + a.transpose(0, 2, 1)) * 0.5
    a -= a.mean(axis=1, keepdims=True)
    a -= a.mean(axis=2, keepdims=True)
    for i, block in enumerate(a):
        vals, vecs = np.linalg.eigh(block)
        if vals.min() < -1e-10:
            block = (vecs * vals.clip(min=0)) @ vecs.T
        size = np.trace(block) / len(block)
        a[i] = block / size if size > 1e-10 else 0
    return a


def leave_one_out(kernel: np.ndarray, penalty: float = 0.25) -> np.ndarray:
    """Return one row of ridge prediction weights per held-out photograph.

    Project the constant out of the inverse to allow an unpenalized intercept.
    Dividing each row by its diagonal gives the held-out residual operator.
    """
    k = np.asarray(kernel, dtype=float)
    if (
        k.ndim != 2
        or k.shape[0] != k.shape[1]
        or len(k) < 2
        or not np.isfinite(k).all()
        or not np.allclose(k, k.T)
        or not np.isfinite(penalty)
        or penalty <= 0
    ):
        raise ValueError("Expected a symmetric kernel and a positive penalty.")
    inverse = np.linalg.inv(k + np.eye(len(k)) * penalty)
    total = inverse.sum(axis=1)
    centered = inverse - np.outer(total, total) / total.sum()
    diagonal = centered.diagonal()
    if not np.all(diagonal > 0):
        raise ValueError("Invalid kernel for ridge prediction.")
    weights = -centered / diagonal[:, None]
    np.fill_diagonal(weights, 0)
    return weights


def geometry(similarity: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Summarize how well predictions in one view transfer to the other views."""
    views = kernels(similarity)
    weights, fields = [], []
    for group in GROUPS:
        w = leave_one_out(views[list(group)].mean(0))
        weights.append(w)
        residual = np.eye(len(w)) - w
        # For a centered representation X, K=X X'. No need to load X.
        gram = residual @ views
        error = np.einsum("ij,vij->iv", residual, gram)
        direction = np.diagonal(gram, axis1=1, axis2=2).T
        fields.extend(
            [
                w.max(1),
                w.min(1),
                np.abs(w).sum(1),
                (w**2).sum(1),
                np.log1p(np.maximum(error, 0)),
                direction,
            ]
        )
    return np.stack(weights), _standard(np.column_stack(fields)).clip(-4, 4)


def differences(weights: np.ndarray, scores: np.ndarray) -> np.ndarray:
    """Compare signed errors with the spread of the supporting alternatives."""
    scores = np.asarray(scores, dtype=float)
    if (
        scores.ndim != 2
        or weights.shape != (len(GROUPS), len(scores), len(scores))
        or not np.isfinite(scores).all()
        or not np.isfinite(weights).all()
        or np.any(np.diagonal(weights, axis1=1, axis2=2) != 0)
        or not np.allclose(weights.sum(axis=2), 1)
    ):
        raise ValueError("Expected aligned scores and leave-one-out weights.")
    values = _standard(scores)
    fields = []
    for w in weights:
        residual = values - w @ values
        # Regression weights may be negative. Use unsigned mass for variance.
        mass = np.abs(w)
        mass /= mass.sum(axis=1, keepdims=True)
        variance = mass @ (values**2) - (mass @ values) ** 2
        fields.extend([residual, residual / np.sqrt(0.25 + variance.clip(min=0))])
    return _standard(np.column_stack(fields)).clip(-4, 4)


def intercepts(logits: np.ndarray, count: int) -> np.ndarray:
    """Find one intercept per trip to give the requested expected count."""
    if (
        logits.ndim != 2
        or not 0 < count < logits.shape[1]
        or not np.isfinite(logits).all()
    ):
        raise ValueError("Expected finite logits and an interior count.")
    target = np.log(count / (logits.shape[1] - count))
    low = target - logits.max(axis=1, keepdims=True)
    high = target - logits.min(axis=1, keepdims=True)
    current = target - logits.mean(axis=1, keepdims=True)
    for _ in range(80):
        p = 1 / (1 + np.exp(np.clip(-logits - current, -700, 700)))
        err = p.sum(axis=1, keepdims=True) - count
        done = abs(err) < 1e-10
        if done.all():
            return current
        low = np.where(err < 0, current, low)
        high = np.where(err > 0, current, high)
        step = current - err / np.maximum((p * (1 - p)).sum(1, keepdims=True), 1e-14)
        proposed = np.where((step > low) & (step < high), step, (low + high) / 2)
        current = np.where(done, current, proposed)
    raise ArithmeticError("Could not match the requested number of choices.")


def objective(
    coefficients: np.ndarray,
    fields: np.ndarray,
    target: np.ndarray,
    offsets: np.ndarray,
    penalty: float,
    count: int = 10,
) -> tuple[float, np.ndarray]:
    """Profile out the intercept on each training trip and differentiate."""
    if (
        fields.ndim != 3
        or fields.shape[:2] != target.shape
        or target.shape != offsets.shape
        or coefficients.shape != fields.shape[2:]
        or not np.isfinite(penalty)
        or penalty <= 0
        or not np.allclose(target.sum(axis=1), count, atol=1e-5, rtol=0)
        or np.any((target < 0) | (target > 1))
    ):
        raise ValueError("Expected aligned training trips and fractional votes.")
    matrix = fields.reshape(-1, len(coefficients))
    logits = offsets + (matrix @ coefficients).reshape(target.shape)
    logits += intercepts(logits, count)
    p = 1 / (1 + np.exp(np.clip(-logits, -700, 700)))
    cost = (np.logaddexp(0, logits) - target * logits).sum()
    cost += 0.5 * penalty * (coefficients @ coefficients)
    # The derivative in the intercept direction vanishes at this optimum.
    gradient = (p - target).ravel() @ matrix + penalty * coefficients
    return float(cost), gradient
