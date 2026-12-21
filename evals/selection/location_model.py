"""Cross-fitted predictions of details chosen by AI editors. See LOCATIONS.md."""

from __future__ import annotations

import numpy as np

from . import changed_areas, locations


def targets(votes: list[tuple[str, str]]) -> np.ndarray:
    """An unlocalized vote contributes equally to all sixteen cells."""
    one = np.eye(16, dtype=np.float64)
    values = dict(zip(locations.CELLS, one, strict=True))
    values[locations.GLOBAL] = one.mean(axis=0)
    if not votes:
        raise ValueError("No locations provided.")
    try:
        return np.stack([(values[a] + values[b]) / 2 for a, b in votes])
    except (TypeError, KeyError) as e:
        raise ValueError("Invalid editor location.") from e


def prior(y: np.ndarray) -> np.ndarray:
    a = np.asarray(y, dtype=np.float64)
    if (
        a.ndim != 2
        or a.shape[1] != 16
        or not a.size
        or not (a >= 0).all()
        or not np.allclose(a.sum(1), 1.0, atol=1.0e-10, rtol=0.0)
    ):
        raise ValueError("Expected distributions over sixteen cells.")
    return (a.sum(axis=0) + 1) / (len(a) + 16)


def center(cells: np.ndarray) -> np.ndarray:
    x = np.asarray(cells, dtype=np.float32)
    if x.ndim != 3 or x.shape[1] != 16 or not x.size or not np.isfinite(x).all():
        raise ValueError("Expected a finite set of sixteen feature vectors per photo.")
    # Subtracting a reference before the mean keeps constant grids exactly zero.
    a = x - x[:, :1]
    a -= a.mean(axis=1, keepdims=True)
    lengths = np.linalg.norm(a, axis=-1, keepdims=True)
    return a / np.where(lengths > 0, lengths, 1.0)


def log_probs(logits: np.ndarray) -> np.ndarray:
    x = np.asarray(logits, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != 16 or not len(x) or not np.isfinite(x).all():
        raise ValueError("Expected sixteen finite scores per frame.")
    shifted = x - x.max(axis=1, keepdims=True)
    return shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))


def contribution(
    x: np.ndarray, y: np.ndarray, w: np.ndarray, log_prior: np.ndarray
) -> tuple[float, np.ndarray]:
    """A block of the summed cross entropy. Add the L2 term once per fit."""
    if (
        x.ndim != 3
        or x.shape[1] != 16
        or w.shape != (x.shape[2],)
        or y.shape != x.shape[:2]
        or log_prior.shape != (16,)
    ):
        raise ValueError("Misaligned point predictor inputs.")
    flat = x.reshape(-1, len(w))
    logp = log_probs((flat @ w).reshape(y.shape) + log_prior)
    return -float(np.sum(y * logp)), flat.T @ (np.exp(logp) - y).ravel()


def compare(
    observed: list[tuple[str, str]], baseline: np.ndarray, predicted: np.ndarray
) -> dict:
    """Count both local votes independently and agreed details once per photo."""
    labels = {c: i for i, c in enumerate(locations.CELLS)}
    labels[locations.GLOBAL] = -1
    try:
        y = np.array([[labels[a], labels[b]] for a, b in observed])
    except (TypeError, KeyError) as e:
        raise ValueError("Invalid editor location.") from e
    a, b = log_probs(baseline), log_probs(predicted)
    if not len(observed) or len(observed) != len(a) or a.shape != b.shape:
        raise ValueError("Expected one pair of predictions for each annotated photo.")

    def measure(keep: np.ndarray) -> dict:
        i, j = np.nonzero(keep)
        observed_cells = y[i, j]

        def counts(x: np.ndarray) -> dict:
            return dict(
                correct=int(np.sum(x.argmax(axis=1)[i] == observed_cells)),
                loss=float(-x[i, observed_cells].mean()) if len(i) else None,
            )

        return dict(n=len(i), prior=counts(a), learned=counts(b))

    matched = (y[:, 0] == y[:, 1]) & (y[:, 0] >= 0)
    one = np.zeros_like(y, dtype=bool)
    one[:, 0] = matched
    local = measure(y >= 0)
    n = local["n"]
    first, second = local["prior"], local["learned"]
    return dict(
        local=local,
        agreed=measure(one),
        outside=measure((y >= 0) & ~np.isin(y, [labels[k] for k in locations.CENTER])),
        eligible=bool(
            n
            and 10 * (second["correct"] - first["correct"]) >= n
            and second["loss"] < first["loss"]
        ),
    )


def summaries(
    cells: np.ndarray, pairs: changed_areas.Matches, scores: np.ndarray
) -> dict[str, np.ndarray]:
    """At fixed assignment, compare a focal area with its own image and its neighbors."""
    area = np.exp(log_probs(scores))
    w = changed_areas.align(pairs, "assigned")
    if len(cells) != len(area) or cells.shape[1] != 16:
        raise ValueError("Expected one set of scores per matched frame.")
    point_weights = changed_areas.Alignment(
        w.partner, w.frame, np.broadcast_to(area[:, None, :], w.area.shape)
    )
    values = changed_areas.summaries(cells, pairs.neighbors, point_weights)
    return dict(
        area=values["area"],
        local=values["area"] - values["mean"],
        difference=values["difference"],
        contrast=values["contrast"],
    )
