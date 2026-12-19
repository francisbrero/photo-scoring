"""Fit an experimental second pass using only the 142 development trips."""

import argparse
import json
from dataclasses import dataclass
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np
from scipy.linalg import cholesky, eigh, solve_triangular
from scipy.optimize import minimize
from scipy.special import expit

from photo_score.storage.cache import Cache

from . import editor, editor_albums, expansion, expansion_albums
from .contenders import _COMPONENTS, Album, Model
from .fit_editor import _steps, cached_album, coefficients
from .repeatability import development_shortlists


@dataclass
class Example:
    album: Album
    edits: dict[str, list[int]]
    steps: tuple[np.ndarray, ...]
    fold: int

    def targets(self) -> np.ndarray:
        hits = np.zeros(len(self.album.ids))
        for picks in self.edits.values():
            hits[np.array(picks) - 1] += 0.5
        return hits

    def sample(self, *, extended: bool) -> tuple[np.ndarray, ...]:
        end = 40 if extended else 20
        return self.album.design, *(part[:end] for part in self.steps)


def _choices(
    assessments: dict, scenes: dict, edits: dict, broad: list[int]
) -> tuple[np.ndarray, ...]:
    ids = sorted(assessments)
    pooled = np.array([assessments[k].vectors()[0] for k in ids])
    vision = np.array([scenes[k].vector() for k in ids])
    targets = [np.array(edits[k]) - 1 for k in ("primary", "repeat")]
    short = _steps(pooled, vision, targets)
    short[-1].reshape(2, 10)[:, 5:] = 0.4
    long = _steps(pooled, vision, [np.array(broad) - 1])
    # The third editor's first ten condition the options for the next twenty.
    # Only the latter decisions contribute additional training loss.
    long[-1][:] = 0.5
    return tuple(np.concatenate((a, b[10:])) for a, b in zip(short, long, strict=True))


def development() -> dict[str, Example]:
    old = editor_albums.folders()
    root = expansion_albums.EXPANSION
    extra = expansion_albums.folders(root, expansion_albums.manifest())
    trips = editor.load_trips(old | extra)
    repeats = json.loads(Path(__file__).with_name("editor-repeat.json").read_text())
    edits = {
        key: {"primary": row, "repeat": repeats[key]}
        for key, row in editor.choices().items()
    } | expansion.choices()
    longer = development_shortlists()
    if trips.keys() != edits.keys() or trips.keys() != longer.keys() | {"ams"}:
        raise ValueError("Incomplete training data.")
    original = Cache(editor_albums.ROOT / "eval.db")
    more = Cache(root / "eval.db")
    samples = {}
    for i, (name, labels) in enumerate(edits.items()):
        ids = sorted(p.image_id for p in trips[name])
        for edit in labels.values():
            editor.reference(ids, edit)
        source = original if name in old else more
        pair = cached_album(source, ids, name, use_siglip=True)
        steps = _choices(*pair, labels, longer[name]) if name != "ams" else ()
        samples[name] = Example(Album.from_cache(*pair), labels, steps, i % 5)
    return samples


def training(data: dict[str, Example], exclude: set[int]) -> list[Example]:
    return [s for name, s in data.items() if name != "ams" and s.fold not in exclude]


def projections(samples: list[Example]) -> tuple[np.ndarray, np.ndarray]:
    return (
        coefficients([s.sample(extended=False) for s in samples]),
        coefficients([s.sample(extended=True) for s in samples]),
    )


def calibrate(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Logistic readout from cross-fitted predictions of the two prior edits."""
    scale = np.maximum(1e-7, x.std(axis=0))
    x = (x - x.mean(axis=0)) / scale

    def loss(w: np.ndarray) -> tuple[float, np.ndarray]:
        value = x @ w[:-1] + w[-1]
        objective = (np.logaddexp(value, 0) - y * value).sum()
        residual = expit(value) - y
        gradient = np.r_[residual @ x + 25 * w[:-1], residual.sum()]
        return objective + 12.5 * (w[:-1] @ w[:-1]), gradient

    initial = np.zeros(x.shape[1] + 1)
    initial[-1] = np.log(1 / 9)
    fit = minimize(
        loss,
        initial,
        jac=True,
        method="L-BFGS-B",
        options={"ftol": 1e-11, "maxiter": 600},
    )
    if not fit.success:
        raise ValueError(fit.message)
    # The final ordering standardizes scores, eliminating the intercept.
    return fit.x[:-1] / scale


def _factor(linear: np.ndarray, directions: np.ndarray) -> np.ndarray:
    """Factor the linear plus degree-two kernel without building outer products."""
    matrix = linear @ linear.T
    for start in range(0, len(matrix), 256):
        block = slice(start, start + 256)
        matrix[block] += 5.0 * (directions[block] @ directions.T) ** 2
    matrix.flat[:: len(matrix) + 1] += 0.0001
    return cholesky(matrix.T, lower=True, overwrite_a=True)


def quadratic(samples: list[Example]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Recover a compact projection without exporting any training vectors."""
    x = np.concatenate([s.album.design for s in samples], dtype=np.float32)
    u = np.concatenate([s.album.directions() for s in samples], dtype=np.float32)
    factor = _factor(x, u)
    chosen, mask, costs, weights = [
        np.stack(parts) for parts in zip(*(s.steps for s in samples), strict=True)
    ]

    def loss(w: np.ndarray) -> tuple[float, np.ndarray]:
        values = (factor @ w[:-2].astype("f")).reshape(len(samples), 1, -1)
        logits = values - costs @ w[-2:]
        logits[mask] = -np.inf
        logits -= logits.max(axis=2, keepdims=True)
        prob = np.exp(logits)
        sums = prob.sum(axis=2, keepdims=True)
        total = np.sum(
            weights[..., 0]
            * (np.log(sums[..., 0]) - logits[chosen].reshape(weights.shape[:2]))
        )
        residual = weights * (prob / sums - chosen)
        image = residual.sum(axis=1).ravel().astype("f") @ factor
        cost = -residual.ravel() @ costs.reshape(-1, 2)
        return total + 0.5 * (w @ w), np.r_[image, cost] + w

    fit = minimize(
        loss,
        np.zeros(len(x) + 2),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 250},
    )
    if not fit.success:
        raise ValueError(fit.message)
    alpha = solve_triangular(factor.T, fit.x[:-2].astype("f"), lower=False)
    matrix = 5.0 * (u.T @ (alpha[:, None] * u))
    eigenvalues, vectors = eigh(matrix, driver="evd", overwrite_a=True)
    order = np.argsort(-np.abs(eigenvalues))[:_COMPONENTS]
    eigenvalues = eigenvalues[order]
    basis = vectors[:, order].T * np.sqrt(abs(eigenvalues))[:, None]
    # Eigenvectors have an arbitrary sign. Orient the largest entry positively.
    peak = np.argmax(abs(basis), axis=1)
    basis[basis[np.arange(len(peak)), peak] < 0] *= -1
    return alpha @ x, basis.astype("<f2"), np.sign(eigenvalues)


def fit(data: dict[str, Example], pairs: dict, outer: int | None = None) -> Model:
    samples = training(data, set() if outer is None else {outer})
    rows = []
    for sample in samples:
        key = frozenset({outer, sample.fold} - {None})
        original, wide = pairs[key]
        rows.append(sample.album.context(wide, original))
    head = calibrate(np.vstack(rows), np.concatenate([s.targets() for s in samples]))
    if outer is None:
        original, wide = projections(samples)
    else:
        original, wide = pairs[frozenset({outer})]
    return Model(original, wide, *quadratic(samples), head)


def run(data: dict[str, Example], dest: Path | None) -> dict:
    pairs = {}
    for a, b in combinations_with_replacement(range(5), 2):
        if dest and a != b:
            continue
        pairs[frozenset({a, b})] = projections(training(data, {a, b}))
    if dest:
        fit(data, pairs).save(dest)
        return {"trained": len(training(data, set()))}
    orders = {"baseline": {}, "candidate": {}}
    for fold in range(5):
        model = fit(data, pairs, fold)
        for k, s in data.items():
            if s.fold == fold:
                orders["baseline"][k] = model.baseline(s.album)
                orders["candidate"][k] = model.order(s.album)
    ids = {k: s.album.ids for k, s in data.items()}
    edits = {k: s.edits for k, s in data.items()}
    return {k: expansion.evaluate(ids, rows, edits) for k, rows in orders.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        help="Fit all training trips instead of evaluating five folds.",
    )
    args = parser.parse_args()
    print(json.dumps(run(development(), args.out), indent=2))
