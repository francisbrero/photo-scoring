"""Fit an experimental second pass with fixed validation folds on 142 trips."""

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

from . import editor, editor_albums, expansion, expansion_albums, supplement
from .contenders import _COMPONENTS, Album, Model
from .fit_editor import _steps, cached_album, coefficients
from .repeatability import development_shortlists


@dataclass
class Example:
    album: Album
    edits: dict[str, list[int]]
    steps: tuple[np.ndarray, ...]
    fold: int
    training_only: bool = False

    def targets(self) -> np.ndarray:
        hits = np.zeros(len(self.album.ids))
        for picks in self.edits.values():
            hits[np.array(picks) - 1] += 0.5
        return hits

    def sample(self, *, extended: bool) -> tuple[np.ndarray, ...]:
        end = None if extended else 20
        return self.album.design, *(part[:end] for part in self.steps)


def _choices(
    assessments: dict,
    scenes: dict,
    edits: dict,
    broad: list[int],
    alternative: list[int] | None = None,
) -> tuple[np.ndarray, ...]:
    ids = sorted(assessments)
    pooled = np.array([assessments[k].vectors()[0] for k in ids])
    vision = np.array([scenes[k].vector() for k in ids])
    targets = [np.array(edits[k]) - 1 for k in ("primary", "repeat")]
    short = _steps(pooled, vision, targets)
    short[-1].reshape(2, 10)[:, 5:] = 0.4
    sequences = [np.array(broad) - 1]
    if alternative is not None:
        sequences.append(np.array(alternative) - 1)
    long = _steps(pooled, vision, sequences)
    # Condition on the first ten. Give extensions equal shares of the same loss.
    long[-1][:] = 0.5 / len(sequences)
    extra = np.arange(len(long[0])) % 30 >= 10
    return tuple(
        np.concatenate((a, b[extra])) for a, b in zip(short, long, strict=True)
    )


def development(
    *, extra_training: bool = False, paired: bool = False, additional: int = 0
) -> dict[str, Example]:
    old = editor_albums.folders()
    root = expansion_albums.EXPANSION
    extra = expansion_albums.folders(root, expansion_albums.manifest())
    added = supplement.manifest() if extra_training else {}
    extra_edits = supplement.choices() if extra_training else {}
    if additional:
        from .scale import training as additional_training

        if not extra_training or not paired:
            raise ValueError("Use the full paired training setup with extra trips.")
        albums, labels = additional_training(additional)
        added = added | albums
        extra_edits = extra_edits | labels
    validation = old.keys() | extra.keys()
    if (
        validation != supplement.VALIDATION_FOLDS.keys()
        or not old.keys().isdisjoint(extra)
        or not validation.isdisjoint(added)
    ):
        raise ValueError(
            "Expected the frozen validation trips and separate training trips."
        )
    folds = supplement.VALIDATION_FOLDS | supplement.folds(added)
    trips = editor.load_trips(old | extra | expansion_albums.folders(root, added))
    repeats = json.loads(Path(__file__).with_name("editor-repeat.json").read_text())
    edits = {
        key: {"primary": row, "repeat": repeats[key]}
        for key, row in editor.choices().items()
    } | expansion.choices()
    longer = development_shortlists()
    second = development_shortlists(shuffled=True) if paired else longer.copy()
    if extra_training:
        for name, row in extra_edits.items():
            edits[name] = {k: v[:10] for k, v in row.items()}
            longer[name], second[name] = row["primary"], row["repeat"]
    if trips.keys() != edits.keys() or trips.keys() != longer.keys() | {"ams"}:
        raise ValueError("Incomplete training data.")
    original = Cache(editor_albums.ROOT / "eval.db")
    more = Cache(root / "eval.db")
    samples = {}
    for name in folds:
        labels = edits[name]
        ids = sorted(p.image_id for p in trips[name])
        for edit in labels.values():
            editor.reference(ids, edit)
        source = original if name in old else more
        pair = cached_album(source, ids, name, use_siglip=True)
        steps = ()
        if name != "ams":
            # A duplicate extension with half the weight keeps the training arrays
            # rectangular when only the new trips have a second long edit.
            other = second[name] if paired or extra_training else None
            steps = _choices(*pair, labels, longer[name], other)
        samples[name] = Example(
            Album.from_cache(*pair),
            labels,
            steps,
            folds[name],
            name in added,
        )
    return samples


def training_items(data: dict[str, Example], exclude: set[int]) -> dict[str, Example]:
    return {k: s for k, s in data.items() if k != "ams" and s.fold not in exclude}


def training(data: dict[str, Example], exclude: set[int]) -> list[Example]:
    return list(training_items(data, exclude).values())


def projections(samples: list[Example]) -> tuple[np.ndarray, np.ndarray]:
    return (
        coefficients([s.sample(extended=False) for s in samples]),
        coefficients([s.sample(extended=True) for s in samples]),
    )


def calibrate(x: np.ndarray, y: np.ndarray, *, l2: float = 25.0) -> np.ndarray:
    """Logistic readout from cross-fitted predictions of the two prior edits."""
    scale = np.maximum(1e-7, x.std(axis=0))
    x = (x - x.mean(axis=0)) / scale

    def loss(w: np.ndarray) -> tuple[float, np.ndarray]:
        value = x @ w[:-1] + w[-1]
        objective = (np.logaddexp(value, 0) - y * value).sum()
        residual = expit(value) - y
        gradient = np.r_[residual @ x + l2 * w[:-1], residual.sum()]
        return objective + 0.5 * l2 * (w[:-1] @ w[:-1]), gradient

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
    validation = {k: s for k, s in data.items() if not s.training_only}
    orders = {"baseline": {}, "candidate": {}}
    for fold in range(5):
        model = fit(data, pairs, fold)
        for k, s in validation.items():
            if s.fold == fold:
                orders["baseline"][k] = model.baseline(s.album)
                orders["candidate"][k] = model.order(s.album)
    ids = {k: s.album.ids for k, s in validation.items()}
    edits = {k: s.edits for k, s in validation.items()}
    return {k: expansion.evaluate(ids, rows, edits) for k, rows in orders.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        help="Fit all training trips instead of evaluating five folds.",
    )
    parser.add_argument(
        "--paired",
        action="store_true",
        help="Include the shuffled long edits of the original training trips.",
    )
    parser.add_argument(
        "--extra-training",
        action="store_true",
        help="Add the training-only albums to the fit.",
    )
    args = parser.parse_args()
    data = development(extra_training=args.extra_training, paired=args.paired)
    print(json.dumps(run(data, args.out), indent=2))
