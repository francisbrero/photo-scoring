"""Evaluate the frozen view comparison and a one-way history experiment."""

import argparse
import base64
import json
from pathlib import Path

from evals.bursts.prepare import COLLECTION_IDS, REFERENCE_SHA256
from evals.selection.dataset import albums, records, references
from evals.selection.ranking import opaque_photos
from evals.selection.views import view_scores
from photo_score.inference.local import curator
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import evaluate_keepers

from . import landscapes
from .prepare import SELECTION, SHOOTS, verified


def inputs(root: Path, study: str) -> dict[str, list[ImageRecord]]:
    if study in ("dev", "holdout"):
        return {name: records(root, name) for name in albums(study)}
    if study == "bursts":
        return {"series": opaque_photos(root, COLLECTION_IDS["test"], 494)}
    projects = landscapes.PROJECTS if study == "landscapes" else SHOOTS
    return {
        name: opaque_photos(root / name, collection, n)
        for name, (collection, n) in projects.items()
    }


def answers(root: Path, study: str) -> dict[str, list[str]]:
    if study in ("dev", "holdout"):
        return {
            name: [k for k, v in references(root, name).items() if v == 5]
            for name in albums(study)
        }
    if study == "bursts":
        data = verified(root / "private" / "reference.json", REFERENCE_SHA256["test"])
        return {
            "series": [
                p["id"]
                for s in json.loads(data)["scenes"]
                for p in s["candidates"]
                if p["rank"] == 1
            ]
        }
    key = landscapes.SELECTION if study == "landscapes" else SELECTION
    return json.loads(verified(root / "selection.json", key))


def transfer(
    cache: Cache, history: list[str], picks: list[str], base: dict[str, float]
) -> list[list[str]]:
    """One real order, then 999 controls. No target choices are an input."""
    import numpy as np

    from evals.selection.personalization import WEIGHT, _z, ridge

    def features(ids):
        vectors = []
        for image_id in ids:
            row = cache.get_inference(image_id, curator.MODEL, curator.REVISION)
            if row is None:
                raise ValueError("Missing prior Curator assessment.")
            data = curator.Assessment.model_validate(row.raw_response)
            raw = base64.b64decode(data.embedding, validate=True)
            vectors.append(np.frombuffer(raw, dtype="<f4"))
        x = np.asarray(vectors, dtype=float)
        norm = np.linalg.norm(x, axis=1, keepdims=True)
        if not np.allclose(norm, 1):
            raise ValueError("Invalid history features.")
        return x / norm

    selected = set(picks)
    if selected.difference(history) or not selected or set(history).intersection(base):
        raise ValueError("History must be a separate, labeled project.")
    target = sorted(base)
    x, y = features(history), features(target)
    binary = np.array([int(k in selected) for k in history])
    rng = np.random.default_rng(42)
    labels = np.column_stack([binary] + [rng.permutation(binary) for _ in range(999)])
    residuals = ridge(x @ x.T, y @ x.T, labels)
    scores = _z(np.array([base[k] for k in target]))[:, None] + WEIGHT * residuals
    return [[target[i] for i in np.argsort(-col, kind="stable")] for col in scores.T]


def run(root: Path, study: str) -> dict:
    photos = inputs(root, study)
    cache = Cache(root / "eval.db")
    scores = {name: view_scores(cache, records) for name, records in photos.items()}
    orders = {
        name: {
            key: sorted(sorted(values), key=values.get, reverse=True)
            for key, values in methods.items()
        }
        for name, methods in scores.items()
    }
    # Keep both projects' independent orders fixed before opening any answer key.
    labels = answers(root, study)
    output = {}
    for name, methods in orders.items():
        ids = [r.image_id for r in photos[name]]
        output[name] = {
            key: evaluate_keepers(ids, labels[name], order).model_dump(
                include={"hits", "min_review_for_90", "unscored"}
            )
            for key, order in methods.items()
        }
    if study == "landscapes":
        later = scores["walks"]["reference"]
        rankings = transfer(
            cache, sorted(scores["night"]["reference"]), labels["night"], later
        )
        reports = [
            evaluate_keepers(list(later), labels["walks"], order) for order in rankings
        ]
        real = reports[0]
        controls = sorted(r.hits for r in reports[1:])
        output["history"] = {
            "hits": real.hits,
            "min_review_for_90": real.min_review_for_90,
            "shuffled_mean": sum(controls) / len(controls),
            "shuffled_p95": controls[949],
            "shuffled_at_least_as_good": sum(n >= real.hits for n in controls),
        }
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument(
        "--study",
        required=True,
        choices=("dev", "holdout", "bursts", "shoots", "landscapes"),
    )
    args = parser.parse_args()
    print(json.dumps(run(args.data, args.study), indent=2))
