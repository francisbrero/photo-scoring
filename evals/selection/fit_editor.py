"""Fit Travel editor on public development trips. No held-out inputs are read."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.optimize import minimize

from photo_score.inference.local import curator, siglip
from photo_score.storage.cache import Cache
from photo_score.triage.editor import editor_priorities, siglip_priorities
from photo_score.triage.selection import saved_prediction, saved_scene

from .editor import choices, inputs, measure, reference
from .editor_albums import ROOT, development


def _features(block: np.ndarray) -> np.ndarray:
    centered = block - block.mean(axis=0)
    return centered / max(1e-6, np.sqrt(np.mean(np.sum(centered**2, axis=1))))


def _steps(
    clip: np.ndarray, vision: np.ndarray, edits: list[list[int]]
) -> tuple[np.ndarray, ...]:
    """Build the available options and similarity to prior choices at each step."""
    n = len(clip)
    selected = []
    masks = []
    costs = []
    weights = []
    for edit in edits:
        taken = np.zeros(n, dtype=bool)
        covered = np.zeros((n, 2))
        for index, pick in enumerate(edit):
            selected.append(np.arange(n) == pick)
            masks.append(taken.copy())
            costs.append(np.sqrt(covered))
            weights.append((1 if index < 5 else 0.6) / len(edits))
            taken[pick] = True
            similarity = np.column_stack((clip @ clip[pick], vision @ vision[pick]))
            covered += (np.maximum(0.0, similarity - 0.70) / 0.30) ** 2
    return (
        np.array(selected),
        np.array(masks),
        np.array(costs),
        np.array(weights)[:, None],
    )


def _loss(
    w: np.ndarray,
    x: np.ndarray,
    group: np.ndarray,
    chosen: np.ndarray,
    mask: np.ndarray,
    costs: np.ndarray,
    weights: np.ndarray,
) -> tuple[float, np.ndarray]:
    """Conditional log loss with an L2 penalty and its analytic gradient."""
    # Keep large visual matrices at their original precision. The loss and
    # optimizer state remain double precision for every experiment.
    dtype = np.float32 if x.dtype == np.float32 else np.float64
    logits = (x @ w[:-2].astype(dtype, copy=False))[group] - costs @ w[-2:]
    logits[mask] = -np.inf
    logits -= logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    total = exp.sum(axis=1, keepdims=True)
    loss = np.sum(weights[:, 0] * (np.log(total[:, 0]) - logits[chosen]))
    residual = weights * (exp / total - chosen)
    grad = np.zeros(x.shape[:2])
    np.add.at(grad, group, residual)
    image = grad.ravel().astype(dtype, copy=False) @ x.reshape(-1, x.shape[-1])
    cost = -residual.ravel() @ costs.reshape(-1, 2)
    return loss + 0.5 * (w @ w), np.r_[image, cost] + w


def coefficients(samples: list[tuple[np.ndarray, ...]]) -> np.ndarray:
    """Optimize all choices jointly, including the two nuisance costs."""
    features, *steps = zip(*samples, strict=True)
    x = np.stack(features)
    group = np.repeat(np.arange(len(samples)), [len(row) for row in steps[0]])
    result = minimize(
        _loss,
        np.zeros(x.shape[-1] + 2),
        args=(x, group, *(np.concatenate(rows) for rows in steps)),
        method="L-BFGS-B",
        jac=True,
        options={"maxiter": 160},
    )
    if not result.success:
        raise ValueError(result.message)
    # The two nuisance costs model earlier editorial choices during fitting.
    # At inference the variety policy is fixed, including for edits beyond ten.
    return result.x[:-2]


def fit(
    samples: list[tuple[np.ndarray, ...]], *, use_siglip: bool = False
) -> dict[str, tuple[float, ...] | float]:
    rating, *rest = coefficients(samples).tolist()
    if use_siglip:
        # Fold the training scales into the exported coefficients.
        return {
            "RATING": rating * 0.25,
            "POOLED": tuple(rest[:1152]),
            "BLOCK_9": tuple(rest[1152:2304]),
            "BLOCK_18": tuple(rest[2304:3456]),
            "VISION": tuple(v * 0.50 for v in rest[3456:]),
        }
    split = len(rest) // 2
    return {
        "RATING": rating,
        "CLIP": tuple(rest[:split]),
        "VISION": tuple(rest[split:]),
    }


def cached_album(
    cache: Cache, ids: list[str], name: str, *, use_siglip: bool
) -> tuple[dict, dict]:
    """Load every feature or refuse to fit an incomplete album."""
    model = siglip if use_siglip else curator
    backend = "apple-siglip" if use_siglip else "apple-editor"
    assessments = {}
    scenes = {}
    for key in ids:
        row = saved_prediction(key, cache, (model.MODEL, model.REVISION))
        scene = saved_scene(key, cache)
        if not isinstance(row, model.Assessment) or scene is None:
            raise ValueError(f"Run the {backend} development benchmark first ({name}).")
        assessments[key] = row
        scenes[key] = scene
    return assessments, scenes


def training_data(root: Path, *, use_siglip: bool = False) -> tuple[dict, dict]:
    cache = Cache(root / "eval.db")
    primary = choices()
    repeat = json.loads(Path(__file__).with_name("editor-repeat.json").read_text())
    albums = {}
    samples = {}
    sources = development()
    for name, records in inputs().items():
        ids = sorted(r.image_id for r in records)
        assessments, scenes = cached_album(cache, ids, name, use_siglip=use_siglip)
        albums[name] = assessments, scenes
        if name not in sources:
            continue  # Amsterdam from the original study is only a validation trip.
        edits = [
            [ids.index(k) for k in reference(ids, labels[name])]
            for labels in (primary, repeat)
            if name in labels
        ]
        if name not in primary:
            raise ValueError(f"Missing primary edit for {name}.")
        ratings = np.array([[100 * a.score] for a in assessments.values()])
        vision = np.array([a.vector() for a in scenes.values()])
        if use_siglip:
            pooled, middle, late = np.array(
                [a.vectors() for a in assessments.values()]
            ).transpose(1, 0, 2)
            x = np.column_stack(
                [
                    0.25 * _features(ratings),
                    _features(pooled),
                    _features(middle),
                    _features(late),
                    0.5 * _features(vision),
                ]
            )
        else:
            pooled = np.array([a.vector() for a in assessments.values()])
            x = np.column_stack(
                [_features(block) for block in (ratings, pooled, vision)]
            )
        samples[name] = (x, *_steps(pooled, vision, edits))
    if samples.keys() != sources.keys():
        raise ValueError("Incomplete development split.")
    return albums, samples


def cross_validate(albums: dict, samples: dict, *, use_siglip: bool = False) -> dict:
    """Hold out both edits of each trip and replay the actual app policy."""
    from photo_score.triage import _editor_weights as module
    from photo_score.triage.editor import SiglipWeights

    edits = choices()
    results = {}
    for trip, (assessments, scenes) in albums.items():
        weights = fit(
            [s for name, s in samples.items() if name != trip], use_siglip=use_siglip
        )
        if use_siglip:
            model = SiglipWeights(
                **{key.lower(): value for key, value in weights.items()}
            )
            order = list(siglip_priorities(assessments, scenes, weights=model))
        else:
            with patch.multiple(module, **weights):
                order = list(editor_priorities(assessments, scenes))
        results[trip] = measure(list(scenes), order, edits[trip])
    return results


def source(weights: dict, *, recipe: str = "fit_editor", guide: str = "EDITOR") -> str:
    lines = [
        f'"""Generated by evals.selection.{recipe}. See evals/selection/{guide}.md."""',
        "",
        "# fmt: off",
        f"RATING = {weights['RATING']:.9g}",
    ]
    for name in weights:
        if name == "RATING":
            continue
        lines.append(name + " = (")
        values = [f"{v:.9g}" for v in weights[name]]
        for i in range(0, len(values), 5):
            lines.append("    " + ", ".join(values[i : i + 5]) + ",")
        lines.append(")")
    return "\n".join([*lines, "# fmt: on", ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=ROOT)
    parser.add_argument("--cross-validate", action="store_true")
    parser.add_argument(
        "--siglip", action="store_true", help="Fit the Apple silicon SigLIP editor."
    )
    args = parser.parse_args()
    albums, samples = training_data(args.cache_dir, use_siglip=args.siglip)
    if args.cross_validate:
        print(
            json.dumps(
                cross_validate(albums, samples, use_siglip=args.siglip), indent=2
            )
        )
    else:
        print(source(fit(list(samples.values()), use_siglip=args.siglip)), end="")
