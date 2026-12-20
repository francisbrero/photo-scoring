"""Evaluate a new opening order inside the visual editor's first 15 frames."""

import argparse
import json
from collections.abc import Callable
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np

from . import expansion, fit_contenders, fit_visual, mosaic, repeatability, scale
from .contenders import Album, standard
from .fit_contenders import Example
from .fit_visual import Projection


def targets() -> dict[str, np.ndarray]:
    """Every available independent edit gets one vote within its own album."""
    first = repeatability.development_shortlists()
    second = repeatability.development_shortlists(shuffled=True)
    sheet = mosaic.choices()
    edits = mosaic.references() | scale.training()[1]
    result = {}
    for key, pair in edits.items():
        rows = [pair["primary"], pair["repeat"]]
        if key in first:
            rows.extend([first[key], second[key]])
        if key in sheet:
            rows.append(sheet[key]["sheet"])
        votes = np.array([row[:10] for row in rows]) - 1
        strong = np.bincount(votes[:, :5].ravel(), minlength=100) / len(rows)
        chosen = np.bincount(votes.ravel(), minlength=100) / len(rows)
        result[key] = np.column_stack([strong, chosen**2])
    return result


def readout(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    if x.ndim != 3 or x.shape[1] != 100 or y.shape != (*x.shape[:2], 2):
        raise ValueError("Both short targets are required for every training frame.")
    matrix = x.reshape(-1, x.shape[-1])
    return np.column_stack(
        [
            fit_contenders.calibrate(matrix, y[:, :, j].ravel(), l2=penalty)
            for j, penalty in enumerate((400.0, 100.0))
        ]
    )


def order(
    album: Album, original: list[str], estimates: np.ndarray, *, protect: bool = False
) -> list[str]:
    """Reorder a fixed prefix, resolving ties by the hash of each file."""
    if len(original) != 100 or sorted(original) != album.ids:
        raise ValueError("Expected the complete ranking for this 100-frame album.")
    if estimates.shape != (100, 2) or not np.isfinite(estimates).all():
        raise ValueError("Expected two finite scores for each frame.")
    vision, pooled = album.similarities[:2]
    first, rest = map(standard, estimates.T)
    candidates = sorted(album.ids.index(k) for k in original[:15])
    chosen = []
    covered = np.zeros(100)
    nearest = np.zeros(100)
    shared = np.zeros(100)
    previous = np.isin(album.ids, original[:5])
    repeated = np.zeros(100, dtype=bool)
    for position in range(1, 16):
        score = (first if position <= 5 else rest).copy()
        score -= (0.25 if position <= 5 else 0.4) * covered ** (1 / 1.5)
        score -= (
            6 * min(1.0, (5 / position) ** 2) * np.clip((nearest - 0.86) / 0.10, 0, 1)
        )
        if position <= 5:
            score -= 6 * np.clip(
                np.maximum(shared - 0.85, nearest - 0.86) / 0.075, 0, 1
            )
            if protect:
                score[repeated] -= 6
        pick = max(candidates, key=score.__getitem__)
        candidates.remove(pick)
        chosen.append(album.ids[pick])
        joint = (pooled[pick] + vision[pick]) / 2
        if protect and position < 5:
            similar = (joint > 0.80) | (vision[pick] > 0.80)
            repeated |= similar & ~(previous[pick] & previous)
        covered += np.maximum((joint - 0.70) / 0.30, 0) ** 1.5
        nearest = np.maximum(nearest, vision[pick])
        shared = np.maximum(shared, joint)
    return chosen + original[15:]


def fit(
    data: dict[str, Example],
    fields: dict[frozenset[int], Projection],
    votes: dict[str, np.ndarray],
    holdout: int | None,
    *,
    learn: Callable[[np.ndarray, np.ndarray], np.ndarray] = readout,
) -> np.ndarray:
    excluded = {holdout} if holdout is not None else set()
    train = fit_contenders.training_items(data, excluded)
    rows = []
    for key, sample in train.items():
        # Both the outer fold and the training example's fold stay out of this fit.
        projection = fields[frozenset(excluded | {sample.fold})]
        rows.append(projection.features(sample, fit_visual.vectors(key, sample)))
    return learn(np.stack(rows), np.stack([votes[k] for k in train]))


def validate(
    data: dict[str, Example],
    projections: dict[frozenset[int], Projection],
    baseline: dict[str, list[int]],
) -> dict:
    validation = {k: s for k, s in data.items() if not s.training_only}
    if baseline.keys() != validation.keys():
        raise ValueError("Expected every validation trip and no extra training trips.")
    ids = {k: s.album.ids for k, s in validation.items()}
    for row in baseline.values():
        repeatability._check(row, 100)
    original = {k: [ids[k][i - 1] for i in row] for k, row in baseline.items()}
    edits = {k: s.edits for k, s in validation.items()}
    votes = targets()
    proposed = {}
    for g in range(5):
        coefficient = fit(data, projections, votes, g)
        for key, sample in validation.items():
            if sample.fold != g:
                continue
            fields = projections[frozenset({g})].describe(
                sample.album, fit_visual.vectors(key, sample)
            )
            ranked = order(sample.album, original[key], fields @ coefficient)
            if (
                set(ranked[:15]) != set(original[key][:15])
                or ranked[15:] != original[key][15:]
            ):
                raise ValueError("A photo crossed the protected review boundary.")
            proposed[key] = ranked
    return {
        label: expansion.evaluate(ids, rows, edits)
        for label, rows in (("original", original), ("proposed", proposed))
    }


def run(orders: Path) -> dict:
    baseline = json.loads(orders.read_text(encoding="utf-8"))
    data = fit_contenders.development(extra_training=True, paired=True, additional=192)
    projections = {
        frozenset((a, b)): fit_visual.projections(data, {a, b})
        for a, b in combinations_with_replacement(range(5), 2)
    }
    return validate(data, projections, baseline)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("orders", type=Path, help="Validation orders from fit_visual")
    print(json.dumps(run(parser.parse_args().orders), indent=2))
