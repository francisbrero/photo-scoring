"""Fit and independently replay two repeat detectors on the earlier pair votes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import NamedTuple

import numpy as np

from . import finalists, scale, stories, supplement


class Rule(NamedTuple):
    # The intercept is first. Apply the remaining coefficients to raw cosines.
    weights: tuple[float, ...]
    cutoff: float | None
    flagged: int
    agreed: int


def _fit(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Unit penalty in standardized coordinates, no penalty on the intercept."""
    mean, deviation = x.mean(axis=0), x.std(axis=0)
    if np.any(deviation == 0) or not np.isfinite(x).all():
        raise ValueError("Missing or constant similarity measure.")
    design = np.column_stack((np.ones(len(x)), (x - mean) / deviation))
    params = np.zeros(design.shape[1])
    ridge = np.diag([0] + [1] * x.shape[1])
    for _ in range(50):
        scores = design @ params
        prob = np.exp(-np.logaddexp(0.0, -scores))
        df = design.T @ (prob - y) + ridge @ params
        if np.max(np.abs(df)) <= 1e-8:
            slopes = params[1:] / deviation
            return np.r_[params[0] - slopes @ mean, slopes]
        hessian = (design.T * (prob * (1 - prob))) @ design + ridge
        params -= np.linalg.solve(hessian, df)
    raise RuntimeError("Repeat calibration did not converge.")


def threshold(scores: np.ndarray, agreed: np.ndarray) -> tuple[float | None, int, int]:
    """Require 95% agreement here and at every higher cutoff with ample data."""
    if (
        scores.ndim != 1
        or scores.shape != agreed.shape
        or not np.isfinite(scores).all()
        or agreed.dtype != np.bool_
    ):
        raise ValueError("Expected finite scores and one repeat decision per pair.")
    answer = (None, 0, 0)
    for step in range(200, -1, -1):
        above = scores >= step / 20
        total = int(above.sum())
        if total < 200:
            continue
        hits = int(agreed[above].sum())
        if hits * 100 < 95 * total:
            break
        answer = step / 20, total, hits
    return answer


def calibrate(x: np.ndarray, y: np.ndarray, fold: np.ndarray) -> Rule:
    if (
        x.ndim != 2
        or x.shape[1] not in (1, 6)
        or y.shape != (len(x),)
        or y.dtype != np.bool_
        or fold.shape != y.shape
        or set(fold) != set(range(5))
        or not np.all(np.abs(x) <= 1)
    ):
        raise ValueError("Expected cosines and decisions from all five folds.")
    held = np.empty(len(y))
    for group in range(5):
        test = fold == group
        w = _fit(x[~test], y[~test])
        held[test] = w[0] + x[test] @ w[1:]
    return Rule(tuple(map(float, _fit(x, y))), *threshold(held, y))


def _read(name: str) -> dict:
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


def decode(encoded: str) -> np.ndarray:
    """Forty pairs, each with six little-endian binary16 values in vote order."""
    if not isinstance(encoded, str) or len(encoded) != 40 * 6 * 4:
        raise ValueError("Expected all forty pairs.")
    raw = bytes.fromhex(encoded)
    if raw.hex() != encoded:
        raise ValueError("Expected lowercase hexadecimal.")
    return np.frombuffer(raw, dtype="<f2").reshape(40, 6).astype(np.float64)


def training() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    original = _read("story-votes.json")
    closer = _read("finalist-votes.json")
    stories.summarize(original)
    finalists.summarize(closer)
    samples = _read("repeat-cosines.json")
    folds = supplement.folds(supplement.manifest() | scale.training(192)[0])
    if (
        len(folds) != 288
        or not samples.keys() == folds.keys() == original.keys() == closer.keys()
    ):
        raise ValueError("Unexpected set of training trips.")
    features, targets, groups = [], [], []
    for trip, (fold, encoded) in sorted(samples.items()):
        if type(fold) is not int or folds[trip] != fold:
            raise ValueError(f"Incorrect fold for {trip}.")
        features.append(decode(encoded))
        for votes in (original, closer):
            a, b = votes[trip][-2:]
            targets.extend(
                i != "0" and j != "0" for i, j in zip(a[::2], b[::2], strict=True)
            )
        groups.extend([fold] * 40)
    return np.concatenate(features), np.array(targets), np.array(groups)


def replay() -> dict[str, Rule]:
    x, y, folds = training()
    return {
        "apple": calibrate(x[:, 1:2], y, folds),
        "apple-scenes": calibrate(x, y, folds),
    }


if __name__ == "__main__":
    print(
        json.dumps({name: rule._asdict() for name, rule in replay().items()}, indent=2)
    )
