"""Learn a five-photo edit while keeping the first fifteen pictures fixed."""

import argparse
import json
from dataclasses import dataclass
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from photo_score.triage.second_pass import OPENING_WEIGHTS

from . import fit_contenders, fit_visual, opening, shortlist
from .contenders import Album
from .fit_visual import Projection

MODEL = OPENING_WEIGHTS


def _center(scores: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Shift each trip's logits until expected membership sums to five."""
    level = np.partition(scores, -5, axis=1)[:, -5, None]
    lo = scores.min(axis=1, keepdims=True) - 8
    hi = scores.max(axis=1, keepdims=True) + 8
    for _ in range(48):
        logits = scores - level
        p = expit(logits)
        error = p.sum(axis=1, keepdims=True) - 5
        if np.max(np.abs(error)) < 1e-10:
            return logits, p
        lo = np.where(error > 0, level, lo)
        hi = np.where(error < 0, level, hi)
        slope = (p * (1 - p)).sum(axis=1, keepdims=True)
        step = level + error / np.maximum(slope, 1e-12)
        level = np.where((lo <= step) & (step <= hi), step, (lo + hi) / 2)
    raise ValueError("Could not normalize the five-photo probabilities.")


def loss(scores: np.ndarray, votes: np.ndarray) -> tuple[float, np.ndarray]:
    """Cross entropy plus focal loss, including the derivative of the shift."""
    logits, p = _center(scores)
    risk = p * (1 - p)
    keep = np.logaddexp(0, -logits)
    skip = np.logaddexp(0, logits)
    value = votes * (1 + (1 - p) ** 2) * keep + (1 - votes) * (1 + p**2) * skip
    gradient = p - votes
    gradient += votes * (-2 * (1 - p) * risk * keep - (1 - p) ** 3)
    gradient += (1 - votes) * (2 * p * risk * skip + p**3)
    # Implicit differentiation of sum(sigmoid(score - shift)) = 5.
    mass = risk.sum(axis=1, keepdims=True)
    gradient -= risk * gradient.sum(axis=1, keepdims=True) / np.maximum(mass, 1e-30)
    return float(value.sum()), gradient


def readout(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    if (
        x.ndim != 3
        or x.shape[1] != 100
        or y.shape != (*x.shape[:2], 2)
        or not np.isfinite(x).all()
        or not np.all((0 <= y) & (y <= 1))
        or not np.allclose(y[:, :, 0].sum(axis=1), 5)
    ):
        raise ValueError("Expected two targets per image and five top picks per trip.")
    raw = x.reshape(-1, x.shape[-1])
    scale = np.maximum(1e-7, raw.std(axis=0))
    matrix = (raw - raw.mean(axis=0)) / scale

    def objective(w):
        scores = (matrix @ w).reshape(x.shape[:2])
        value, gradient = loss(scores, y[:, :, 0])
        return value + 800 * (w @ w), gradient.ravel() @ matrix + 1600 * w

    result = minimize(
        objective,
        np.zeros(matrix.shape[1]),
        method="L-BFGS-B",
        jac=True,
        options={"ftol": 1e-12, "maxiter": 300},
    )
    if not result.success:
        raise ValueError(result.message)
    rest = fit_contenders.calibrate(raw, y[:, :, 1].ravel(), l2=100)
    return np.column_stack([result.x / scale, rest])


@dataclass
class Opening(Projection):
    readout: np.ndarray

    def order(
        self, album: Album, vectors: np.ndarray, baseline: list[str]
    ) -> list[str]:
        scores = self.describe(album, vectors) @ self.readout
        return shortlist.order(album, baseline, scores, protect=True)

    @classmethod
    def load(cls, path: Path) -> "Opening":
        with np.load(path, allow_pickle=False) as data:
            return cls(**data)

    def save(self, path: Path) -> None:
        with path.open("xb") as file:
            np.savez(file, **vars(self))


def fit(data: dict, projections: dict, holdout: int | None) -> Opening:
    weights = shortlist.fit(
        data, projections, shortlist.targets(), holdout, learn=readout
    )
    if holdout is None:
        projection = fit_visual.projections(data, set())
    else:
        projection = projections[frozenset({holdout})]
    return Opening(**vars(projection), readout=weights)


def verify(data: dict, projections: dict) -> int:
    """Replay the recorded prefixes, ignoring all choices on a held-out trip."""
    frozen = opening.orders()
    if data.keys() != frozen.keys():
        raise ValueError("Missing or unexpected trips.")
    count = 0
    for fold in range(5):
        model = fit(data, projections, fold)
        for key, sample in data.items():
            if sample.fold != fold:
                continue
            before, after = frozen[key]
            ids = sample.album.ids
            prefix = [ids[j - 1] for j in before]
            # Nothing beyond the first fifteen can enter or leave this prefix.
            original = prefix + sorted(set(ids) - set(prefix))
            result = model.order(
                sample.album, fit_visual.vectors(key, sample), original
            )
            if (
                result[:15] != [ids[j - 1] for j in after]
                or result[15:] != original[15:]
            ):
                raise ValueError(f"Different opening edit for {key}.")
            count += 1
    return count


def run(dest: Path | None) -> dict:
    if dest is not None and dest.exists():
        raise FileExistsError(dest)
    data = fit_contenders.development(extra_training=True, paired=True, additional=192)
    projections = {
        frozenset((a, b)): fit_visual.projections(data, {a, b})
        for a, b in combinations_with_replacement(range(5), 2)
        if dest is None or a == b
    }
    if dest is None:
        return {"verified": verify(data, projections)}
    fit(data, projections, None).save(dest)
    return {"trained": len(fit_contenders.training_items(data, set()))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, help="Fit all training trips to a new file."
    )
    print(json.dumps(run(parser.parse_args().out)))
