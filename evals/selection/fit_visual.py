"""Fit the image-only Qwen and SigLIP experiment without opening a test trip."""

import argparse
import json
from dataclasses import dataclass, replace
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from . import expansion, fit_contenders, visual_edit, visual_features
from .fit_contenders import Example
from .fit_editor import coefficients
from .visual_edit import VisualEdit


def first_extension(sample: Example) -> Example:
    """Keep the original second-pass training recipe for the SigLIP branch."""
    if sample.training_only or not sample.steps:
        return sample
    if len(sample.steps[0]) != 60:
        raise ValueError("Both long edits must be available.")
    # Keep both half-weight copies of the original extension, as in
    # fit_contenders.development(extra_training=True, paired=False).
    steps = tuple(np.concatenate((x[:40], x[20:40])) for x in sample.steps)
    return replace(sample, steps=steps)


def vectors(key: str, sample: Example) -> np.ndarray:
    root = visual_features.ROOT / visual_features.REVISION / "features"
    return visual_features.read(root / f"{key}.npz", sample.album.ids)


@dataclass
class Projection:
    original: np.ndarray
    wide: np.ndarray
    visual: np.ndarray

    def features(self, example: Example, views: np.ndarray) -> np.ndarray:
        a = example.album
        parts = visual_edit.project(visual_edit.design(a.quality, views), self.visual)
        return visual_edit.context(a.context(self.wide, self.original), parts, views)


def projections(data: dict[str, Example], exclude: set[int]) -> Projection:
    training = fit_contenders.training_items(data, exclude)
    original, wide = fit_contenders.projections(
        [first_extension(s) for s in training.values()]
    )
    # Qwen learns from both extensions on every training album.
    visual = coefficients(
        [
            (visual_edit.design(s.album.quality, vectors(k, s)), *s.steps)
            for k, s in training.items()
        ]
    )
    return Projection(original, wide, visual)


def preferences(logits: np.ndarray, targets: np.ndarray) -> tuple[float, np.ndarray]:
    """Compare every possible pick with the other frames in its own trip.

    The two editors give each candidate a weight of zero, half or one.
    Rows with no votes have no positive pairs, so omit them from the matrix.
    """
    trips, picks = np.nonzero(targets)
    alternatives = 1 - targets
    mass = alternatives.sum(axis=1)
    weights = targets[trips, picks, None] * alternatives[trips] / mass[trips, None]
    margin = logits[trips, picks, None] - logits[trips]
    loss = np.sum(weights * np.logaddexp(0.0, -margin))
    residual = weights * expit(-margin)
    grad = np.zeros_like(logits)
    np.add.at(grad, trips, residual)
    grad[trips, picks] -= residual.sum(axis=1)
    return float(loss), grad


def calibrate(fields: np.ndarray, targets: np.ndarray) -> np.ndarray:
    """Fit one readout for inclusion and another for within-trip preference."""
    if fields.ndim != 3 or fields.shape[:2] != targets.shape:
        raise ValueError("Each image requires a row of predictors and a target.")
    if (
        not np.all(np.isin(targets, (0.0, 0.5, 1.0)))
        or not np.all(targets.sum(axis=1) == 10)
        or targets.shape[1] != 100
    ):
        raise ValueError("Expected two ten-photo edits from each 100-photo trip.")
    x = fields.reshape(-1, fields.shape[2])
    absolute = fit_contenders.calibrate(x, targets.ravel())
    scale = np.maximum(1e-7, x.std(axis=0))
    x = (x - x.mean(axis=0)) / scale

    def loss(w: np.ndarray) -> tuple[float, np.ndarray]:
        value, gradient = preferences((x @ w).reshape(targets.shape), targets)
        return value + 12.5 * (w @ w), gradient.ravel() @ x + 25 * w

    result = minimize(
        loss,
        np.zeros(x.shape[1]),
        jac=True,
        method="L-BFGS-B",
        options={"ftol": 5e-9, "maxiter": 600},
    )
    if not result.success:
        raise ValueError(result.message)
    return np.column_stack([absolute, result.x / scale])


def fit(
    data: dict[str, Example],
    pairs: dict[frozenset[int], Projection],
    outer: int | None = None,
) -> VisualEdit:
    """The readout sees only predictions fitted outside each example’s fold."""
    reserved = set() if outer is None else {outer}
    training = fit_contenders.training_items(data, reserved)
    fields = []
    for key, sample in training.items():
        projection = pairs[frozenset(reserved | {sample.fold})]
        fields.append(projection.features(sample, vectors(key, sample)))
    labels = np.stack([s.targets() for s in training.values()])
    readout = calibrate(np.stack(fields), labels)
    final = projections(data, set()) if outer is None else pairs[frozenset(reserved)]
    linear, basis, signs = fit_contenders.quadratic(
        [first_extension(s) for s in training.values()]
    )
    return VisualEdit(
        final.original, final.wide, final.visual, linear, basis, signs, readout
    )


def run(dest: Path | None) -> dict:
    data = fit_contenders.development(extra_training=True, paired=True)
    pairs = {}
    for a, b in combinations_with_replacement(range(5), 2):
        if dest and a != b:
            continue
        pairs[frozenset({a, b})] = projections(data, {a, b})
    if dest:
        fit(data, pairs).save(dest)
        return {"trained": len(fit_contenders.training(data, set()))}
    validation = {k: s for k, s in data.items() if not s.training_only}
    orders = {}
    for g in range(5):
        model = fit(data, pairs, g)
        for k, s in validation.items():
            if s.fold == g:
                orders[k] = model.order(s.album, vectors(k, s))
    ids = {k: s.album.ids for k, s in validation.items()}
    edits = {k: s.edits for k, s in validation.items()}
    return expansion.evaluate(ids, orders, edits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        help="Fit all training trips instead of evaluating five folds.",
    )
    print(json.dumps(run(parser.parse_args().out), indent=2))
