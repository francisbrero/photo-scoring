"""Rebuild the optional scene coverage ranking from cached development features."""

import argparse
import json
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from scipy.linalg import cholesky, solve_triangular
from scipy.optimize import minimize
from scipy.special import expit

from photo_score.storage.cache import Cache
from photo_score.triage import coverage

from . import (
    context_audit,
    editor_albums,
    expansion_albums,
    fit_contenders,
    fit_coverage_concepts as concepts,
    fit_editor,
    fit_visual,
    mosaic,
    opening,
    repeatability,
    scale,
    scene_features,
    supplement,
)
from .contenders import standard
from .fit_contenders import Example, training_items

Exclusion = frozenset[int]
TripData = dict[str, Example]
Pair = tuple[np.ndarray, np.ndarray]


@dataclass(frozen=True)
class Ballot:
    extended: tuple[list[int], list[int]]
    targets: np.ndarray


def ballots() -> dict[str, Ballot]:
    """Count each independent edit once at every budget it actually covered."""
    first = repeatability.development_shortlists()
    second = repeatability.development_shortlists(shuffled=True)
    originals = repeatability.development_edits()
    sheet = mosaic.choices()
    longer = {k: (first[k], second[k]) for k in first}
    for key, edits in (supplement.choices() | scale.training(192)[1]).items():
        longer[key] = (edits["primary"], edits["repeat"])
    result = {}
    for key, pair in longer.items():
        rows = list(pair)
        if key in originals:
            rows.extend(originals[key].values())
        if key in sheet:
            rows.append(sheet[key]["sheet"])
        targets = []
        for n in (5, 10, 30):
            votes = np.array([row[:n] for row in rows if len(row) >= n]) - 1
            targets.append(np.bincount(votes.ravel(), minlength=100) / len(votes))
        result[key] = Ballot(pair, np.column_stack(targets).astype(np.float32))
    return result


@dataclass(frozen=True)
class Images:
    pooled: np.ndarray
    vision: np.ndarray
    pe: np.ndarray
    aesthetic: np.ndarray

    def views(self, qwen: np.ndarray) -> list[np.ndarray]:
        first = [self.pooled, self.vision, qwen[:, 0], qwen[:, 2]]
        return [*(coverage._unit(a) for a in first), self.pe, self.aesthetic]


def images(data: TripData) -> dict[str, Images]:
    """Recover the two uncentered image vectors absent from the older design."""
    old = editor_albums.folders()
    original = Cache(editor_albums.ROOT / "eval.db")
    more = Cache(expansion_albums.EXPANSION / "eval.db")
    root = scene_features.ROOT / scene_features.REVISION / "features"
    result = {}
    for key, sample in data.items():
        ids = sample.album.ids
        db = original if key in old else more
        siglip, vision = fit_editor.cached_album(db, ids, key, use_siglip=True)
        result[key] = Images(
            np.array([siglip[k].vectors()[0] for k in ids], dtype=np.float32),
            np.array([vision[k].vector() for k in ids], dtype=np.float32),
            *scene_features.read(root / f"{key}.npz", ids),
        )
    return result


def _costs(sample: Example, views: Images, ballot: Ballot) -> np.ndarray:
    """Recover the original similarity costs after float32 feature storage."""
    rows = [sample.edits[k] for k in ("primary", "repeat")] + list(ballot.extended)
    steps = fit_editor._steps(
        views.pooled.astype(float),
        views.vision.astype(float),
        [np.array(row) - 1 for row in rows],
    )
    # Two ten-photo edits, then the last twenty decisions from each longer edit.
    return steps[2][np.r_[:20, 30:50, 60:80]]


def _project(
    rating: np.ndarray,
    visual: np.ndarray,
    choices: np.ndarray,
    masks: np.ndarray,
    costs: np.ndarray,
    weights: np.ndarray,
) -> np.ndarray:
    """Fit one scene direction and two nuisance terms for earlier choices."""
    n = rating.shape[1]
    a = rating.reshape(-1, 1)
    b = visual.reshape(-1, visual.shape[-1])

    def loss(beta):
        # The projection used two float32 products, followed by float64 loss.
        w = beta[:-2].astype(np.float32)
        h = (a @ w[:1] + b @ w[1:]).reshape(-1, 1, n) - costs @ beta[-2:]
        h[masks] = -np.inf
        h -= h.max(axis=-1, keepdims=True)
        prob = np.exp(h)
        total = prob.sum(axis=-1, keepdims=True)
        selected = h[choices].reshape(choices.shape[:2])
        value = np.sum((np.log(total[..., 0]) - selected) * weights[..., 0])
        delta = (prob / total - choices) * weights
        residual = delta.sum(axis=1).ravel().astype(np.float32)
        gradient = np.concatenate([residual @ a, residual @ b])
        nuisance = -delta.ravel() @ costs.reshape(-1, 2)
        return value + 0.5 * beta @ beta, np.r_[gradient, nuisance] + beta

    result = minimize(
        loss,
        np.zeros(visual.shape[-1] + 3),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 240, "ftol": 5e-9, "maxls": 60},
    )
    if not result.success:
        raise ValueError(result.message)
    return result.x[:-2]


def projections(
    train: TripData, source: dict[str, Images], costs: dict[str, np.ndarray]
) -> Pair:
    rating = np.stack(
        [standard(s.album.quality.astype(np.float32)) for s in train.values()]
    ) * np.float32(0.25 / np.sqrt(2))
    choices = np.stack([s.steps[0] for s in train.values()])
    masks = np.stack([s.steps[1] for s in train.values()])
    penalties = np.stack([costs[k] for k in train])
    weights = next(iter(train.values())).steps[3][None]
    if any(not np.array_equal(s.steps[3], weights[0]) for s in train.values()):
        raise ValueError("Both long edits must have the same weight on every trip.")

    def fit(rows):
        visual = np.stack([coverage.centered(row) for row in rows])
        return _project(rating, visual, choices, masks, penalties, weights)

    return fit(source[k].pe for k in train), fit(source[k].aesthetic for k in train)


def calibrate(
    fields: np.ndarray, targets: np.ndarray, *, allow_four_edits: bool = False
) -> np.ndarray:
    """Fit binary and pairwise readouts with a shared preconditioner."""
    votes = (0.0, 0.25, 0.5, 0.75, 1.0) if allow_four_edits else (0.0, 0.5, 1.0)
    if (
        fields.ndim != 3
        or fields.shape[:2] != targets.shape
        or fields.shape[1] != 100
        or not np.isfinite(fields).all()
        or not np.isin(targets, votes).all()
        or not np.all(targets.sum(axis=1) == 10)
    ):
        count = "two or four" if allow_four_edits else "two"
        raise ValueError(
            f"Expected complete features and {count} ten-photo edits per trip."
        )
    n, size, width = fields.shape
    x = fields.reshape(-1, width).astype(float)
    center, sd = x.mean(axis=0), np.maximum(x.std(axis=0), 1e-7)
    x -= center
    x /= sd
    factor = cholesky(0.065 * (x.T @ x) + 25 * np.eye(width), lower=True)
    inverse = solve_triangular(factor, np.eye(width), lower=True)
    design = x @ inverse.T
    penalty = 25 * (inverse @ inverse.T)
    norm = np.sqrt(n * size * 0.1)

    def loss(theta, pair):
        scores = (design @ theta[:-1]).reshape(n, size)
        if pair:
            value, delta = fit_visual.preferences(scores, targets)
            shift = 0.0
        else:
            scores = scores + theta[-1] / norm - 2.197
            delta = expit(scores) - targets
            value = (np.logaddexp(0.0, scores) - targets * scores).sum()
            shift = delta.sum() / norm
        wd = penalty @ theta[:-1]
        grad = design.T @ delta.ravel() + wd
        return value + 0.5 * theta[:-1] @ wd, np.r_[grad, shift]

    columns = []
    for pair in (False, True):
        result = minimize(
            loss,
            np.zeros(width + 1),
            args=(pair,),
            jac=True,
            method="L-BFGS-B",
            # The larger, 654-album experiment can take more than 120 steps.
            options={"maxiter": 320, "ftol": 1e-10, "maxls": 40},
        )
        if not result.success:
            raise ValueError(result.message)
        columns.append((inverse.T @ result.x[:-1]) / sd)
    return np.column_stack(columns)


def exclusions(holdout: int | None, inner: int | None = None) -> Exclusion:
    """Every training prediction excludes both its own region fold and the test fold."""
    return frozenset(i for i in (holdout, inner) if i is not None)


@dataclass
class Study:
    data: TripData
    source: dict[str, Images]
    edits: dict[str, Ballot]
    text: coverage.Weights
    base: dict[Exclusion, fit_visual.Projection]
    extra: dict[Exclusion, Pair]

    @classmethod
    def prepare(cls, folds: list[int | None], text: coverage.Weights) -> "Study":
        data = fit_contenders.development(
            extra_training=True, paired=True, additional=192
        )
        edits = ballots()
        if set(data) != edits.keys() | {"ams"} or len(edits) != 429:
            raise ValueError("Expected 429 eligible albums and the excluded pilot.")
        # Fail before any optimization if a scene cache is incomplete.
        source = images(data)
        base = {}
        for outer in folds:
            for inner in range(5):
                group = exclusions(outer, inner)
                if group not in base:
                    base[group] = fit_visual.projections(data, set(group))
        costs = {}
        extra = {}
        for group in [*base, *(exclusions(i) for i in folds)]:
            if group not in extra:
                train = training_items(data, set(group))
                for key in train.keys() - costs.keys():
                    costs[key] = _costs(data[key], source[key], edits[key])
                extra[group] = projections(train, source, costs)
        return cls(data, source, edits, text, base, extra)

    def inputs(self, key: str, group: Exclusion) -> tuple[np.ndarray, list[np.ndarray]]:
        sample = self.data[key]
        qwen = fit_visual.vectors(key, sample)
        core = self.base[group].features(sample, qwen)
        return core, self.source[key].views(qwen)

    def fit(self, holdout: int | None) -> coverage.Weights:
        from . import fit_coverage_network

        outer = exclusions(holdout)
        train = training_items(self.data, set(outer))
        shape = (len(train), 100)
        fields = np.empty((*shape, 453))
        hints = np.empty((*shape, 66), np.float32)
        vectors = np.empty((*shape, 7808), np.float16)
        similarities = np.empty((len(train), 4, 100, 100), np.float16)
        for i, (key, sample) in enumerate(train.items()):
            group = exclusions(holdout, sample.fold)
            core, views = self.inputs(key, group)
            parts = [
                coverage.project(core[:, 5], x, w)
                for x, w in zip(views[4:], self.extra[group], strict=True)
            ]
            topics = concepts.language(self.text, views[4])
            fields[i] = coverage.linear_fields(core, parts, topics)
            hints[i] = coverage.overview(core, parts, views)
            vectors[i] = np.hstack(list(coverage.image_fields(views)))
            similarities[i] = np.stack([x @ x.T for x in views[:4]])
        targets = np.stack([s.targets() for s in train.values()])
        votes = np.stack([self.edits[k].targets for k in train])
        pe, aesthetic = self.extra[outer]
        return {
            "perception": pe,
            "aesthetics": aesthetic,
            "linear": calibrate(fields, targets),
            **self.text,
            **fit_coverage_network.fit(vectors, similarities, hints, votes, holdout),
        }

    def verify(self, weights: coverage.Weights, holdout: int) -> int:
        """Check the changed membership of slots 16–30 from the fixed opening."""
        train = training_items(self.data, {holdout})
        samples = fit_visual.quadratic_samples(train, keep_quadratic=True)
        linear, basis, signs = fit_contenders.quadratic(samples)
        prefixes = opening.orders()
        baseline, changes = context_audit.load_changes()
        checked = 0
        for key, sample in self.data.items():
            if sample.training_only or sample.fold != holdout:
                continue
            album = sample.album
            hidden = album.directions() @ basis.T
            logits = album.design @ linear + hidden**2 @ signs
            first = standard(0.8 * album.adjusted(logits) + 0.2 * standard(logits))
            core, views = self.inputs(key, exclusions(holdout))
            scores, topics = coverage.evaluate(weights, first, core, views)
            prefix = [i - 1 for i in prefixes[key][1]]
            result = coverage.order(
                prefix, scores, topics, views[0].astype(float), views[1].astype(float)
            )
            expected = context_audit.apply(
                baseline[key], changes["coverage"].get(key, [])
            )
            if result[:15] != prefix or {i + 1 for i in result[15:30]} != set(expected):
                raise ValueError(f"Different selection for {key} in fold {holdout}.")
            checked += 1
        return checked


def save(path: Path, weights: coverage.Weights) -> None:
    """Validate the complete app artifact before publishing it under a new name."""
    with NamedTemporaryFile(dir=path.parent) as temp:
        np.savez_compressed(temp, **weights)
        temp.flush()
        source = Path(temp.name)
        coverage.load(source)
        path.hardlink_to(source)


def run(
    out: Path | None, fold: int | None = None, text: Path = coverage.WEIGHTS
) -> dict:
    if out is not None and out.exists():
        raise FileExistsError(out)
    if fold is not None and (type(fold) is not int or fold not in range(5)):
        raise ValueError("Choose a fold between zero and four.")
    if find_spec("mlx") is None:
        raise RuntimeError("Training requires the Apple silicon MLX runtime.")
    folds = [fold] if out is not None or fold is not None else list(range(5))
    study = Study.prepare(folds, concepts.read(text))
    if out is not None:
        save(out, study.fit(fold))
        train = training_items(study.data, set(exclusions(fold)))
        return {"trained": len(train), "holdout": fold}
    return {"verified": sum(study.verify(study.fit(g), g) for g in folds)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, help="Write new weights instead of verifying."
    )
    parser.add_argument("--fold", type=int, choices=range(5), help="Withhold one fold.")
    parser.add_argument(
        "--concepts",
        type=Path,
        default=coverage.WEIGHTS,
        help="Text directions, by default the fixed vectors from the app.",
    )
    args = parser.parse_args()
    print(json.dumps(run(args.out, args.fold, args.concepts)))
