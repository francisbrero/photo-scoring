"""Predict later print choices from a photographer's earlier shoot, offline."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from math import log, sqrt
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageStat

from evals.shoots.projects import PROFILE, commitment
from evals.triage.metrics import ranks
from photo_score.inference.image_utils import prepare_preview
from photo_score.inference.local import apple, curator
from photo_score.inference.quick import QuickClient
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.selection import blend, saved_rating, saved_scene

from .history import BLEND
from .public import answers, inputs
from .ranking import rank_collections

if TYPE_CHECKING:
    from numpy import ndarray


# Both Caldwell projects use exactly the same history and shuffled labels.
HISTORY = {
    "ballot": ("assignments", "rainbird"),
    "shadow": ("dense", "trial-a"),
    "studio": ("neighbors", "case-a"),
    "town": ("neighbors", "case-a"),
}
SHUFFLES = 999


@dataclass
class Project:
    ids: list[str]
    features: ndarray
    vision: dict[str, float]
    aesthetic: dict[str, float]


def _light(path: Path) -> float:
    with Image.open(path) as source, prepare_preview(source) as image:
        gray = image.convert("L").resize((160, 120), Image.Resampling.BICUBIC)
        return ImageStat.Stat(gray.crop((0, 0, 160, 40))).mean[0] / 255


def project(root: Path, name: str, photos: list[ImageRecord], score: bool) -> Project:
    """Only unmarked exposures. Normalize each feature within this project."""
    import numpy as np

    if score:
        for mode, criterion in (
            ("quick", "portfolio"),
            ("apple-highlights", "keepers"),
            ("curator", "keepers"),
        ):
            rank_collections(root, [(name, photos)], mode, criterion)
    if not (root / "eval.db").is_file():
        raise ValueError("Run the offline ratings first.")
    db = Cache(root / "eval.db")
    vision, aesthetic = {}, {}
    people, light, attributes = [], [], []
    for photo in sorted(photos, key=lambda p: p.image_id):
        key = photo.image_id
        a = saved_rating(key, db, (apple.MODEL, apple.revision()))
        b = saved_rating(key, db, (curator.MODEL, curator.REVISION))
        scene = saved_scene(key, db)
        attrs = db.get_attributes(
            key, QuickClient.model_name, QuickClient.model_version
        )
        if a is None or b is None or scene is None or attrs is None:
            raise ValueError(f"{name} has missing predictions.")
        vision[key], aesthetic[key] = a, b
        people.append(scene.people)
        light.append(_light(photo.file_path))
        attributes.append(attrs)

    def scale(values):
        x = np.asarray(values, dtype=float)
        return np.clip((x - x.mean()) / max(x.std(), 1e-5), -2, 2)

    def mid(values):
        return ((np.array(ranks(list(values))) - 0.5) / len(values) - 0.5) * sqrt(12)

    def group(*names):
        return scale(sum(mid([getattr(v, k) for v in attributes]) for k in names))

    x = np.column_stack(
        (
            mid(vision.values()),
            mid(aesthetic.values()),
            scale(scale(light) + scale([v.exposure_balance for v in attributes])),
            people,
            group("exposure_balance", "sharpness", "noise_level"),
            group("composition", "subject_strength", "visual_appeal"),
        )
    )
    return Project(list(vision), x, vision, aesthetic)


def fit(x: ndarray, labels: ndarray) -> ndarray:
    """Penalized binary logistic regression toward fixed appeal weights."""
    import numpy as np

    rate = log((labels.sum() + 0.5) / (len(labels) - labels.sum() + 0.5))
    prior = np.array([0.6, 0.25, 0, 0, 0, 0, rate])
    penalty = np.diag([3.0] * 6 + [0.01])
    design = np.column_stack((x, np.ones(len(x))))
    theta = prior.copy()
    for _ in range(10):
        p = 1 / (1 + np.exp(-(design @ theta)))
        grad = design.T @ (labels - p) + penalty @ (prior - theta)
        hessian = (design.T * (p * (1 - p))) @ design + penalty
        step = np.linalg.solve(hessian, grad)
        theta += step
        if np.max(np.abs(step)) < 1e-6:
            break
    return theta[:-1]


def orders(past: Project, picks: list[str], later: Project) -> dict:
    """No later choices, print names or presentation order are inputs."""
    import numpy as np

    keep = set(picks)
    if (
        not keep
        or len(keep) != len(picks)
        or not keep < set(past.ids)
        or set(past.ids).intersection(later.ids)
        or len(set(past.ids)) != len(past.ids)
        or len(set(later.ids)) != len(later.ids)
        or not later.ids
    ):
        raise ValueError("Expected distinct projects and a complete earlier review.")

    def predict(labels):
        values = later.features @ fit(past.features, labels)
        return [later.ids[i] for i in np.argsort(-values, kind="stable")]

    labels = np.array([int(key in keep) for key in past.ids])
    rng = np.random.default_rng(42)
    baselines = {
        "Apple Vision": later.vision,
        "Curator": later.aesthetic,
        BLEND: blend(later.vision, later.aesthetic),
    }
    return {
        method: sorted(later.ids, key=values.get, reverse=True)
        for method, values in baselines.items()
    } | {
        "Profile": predict(labels),
        "shuffled": [predict(rng.permutation(labels)) for _ in range(SHUFFLES)],
    }


def assess(predictions: dict, selections: dict[str, list[str]]) -> dict:
    """Preserve the alignment of the two trials sharing one earlier shoot."""
    pooled = [0] * SHUFFLES
    results = {}
    hits = 0
    for name, methods in predictions.items():
        ids, keep = methods[BLEND], selections[name]
        if not keep or len(methods["shuffled"]) != SHUFFLES:
            raise ValueError("Missing later choices or shuffled controls.")
        results[name] = {
            label: evaluate_keepers(ids, keep, order).model_dump(
                include={
                    "budget",
                    "keeper_count",
                    "hits",
                    "min_review_for_90",
                    "passed",
                }
            )
            for label, order in methods.items()
            if label != "shuffled"
        }
        hits += results[name]["Profile"]["hits"]
        for i, order in enumerate(methods["shuffled"]):
            pooled[i] += evaluate_keepers(ids, keep, order).hits
    return {
        "projects": results,
        "pooled_shuffles": {
            "histogram": dict(Counter(pooled)),
            "at_least_as_good": sum(n >= hits for n in pooled),
            "p95": sorted(pooled)[949],
        },
    }


def run(base: Path, *, freeze: bool, score: bool = False) -> dict:
    future = base / PROFILE.prefix
    targets = inputs(future, PROFILE.prefix)
    if targets.keys() != HISTORY.keys():
        raise ValueError("Unexpected later project list.")
    earlier = {}
    predictions = {}
    for name, (study, source) in HISTORY.items():
        if (study, source) not in earlier:
            root = base / study
            photos = inputs(root, study)[source]
            earlier[study, source] = (
                project(root, source, photos, score),
                answers(root, study)[source],
            )
        past, picks = earlier[study, source]
        later = project(future, name, targets[name], score)
        predictions[name] = orders(past, picks, later)
    frozen = {name: commitment(rows) for name, rows in predictions.items()}
    if freeze:
        return frozen
    if frozen != json.loads(PROFILE.file("orders.json").read_text()):
        raise ValueError(
            "Orders differ from the frozen trial. Recheck the device and ratings."
        )
    return assess(predictions, answers(future, PROFILE.prefix))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument(
        "--score", action="store_true", help="Fill missing offline reviews."
    )
    parser.add_argument(
        "--freeze", action="store_true", help="Keep later selections sealed."
    )
    args = parser.parse_args()
    print(json.dumps(run(args.base, freeze=args.freeze, score=args.score), indent=2))
