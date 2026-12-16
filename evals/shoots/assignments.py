"""Test one independent editing brief against six mismatched descriptions."""

import argparse
import json
from pathlib import Path
from statistics import median

from evals.selection.ranking import rank_collections
from photo_score.storage.cache import Cache
from photo_score.triage.keepers import evaluate_keepers

from . import briefs
from .projects import CONFIRMATION, FIRST, Study, commitment


def rank(root: Path, weights: Path, *, with_vision: bool, study: Study = FIRST) -> dict:
    """Rank the full inputs first and verify unguided orders against the app."""
    projects = study.projects()
    pool = study.inputs(root)
    method = "apple-curator" if with_vision else "curator"
    baseline = rank_collections(root, pool.items(), method, "keepers")
    cache = Cache(root / "eval.db")
    orders = {}
    for name, photos in pool.items():
        phrases = {**briefs.BRIEFS, name: projects[name]["brief"]}
        directions = briefs.directions(weights, phrases)
        trial = briefs.rank(cache, photos, directions, with_vision=with_vision)
        if trial["unguided"] != baseline[name]:
            raise ValueError(f"{name} has a different baseline.")
        orders[name] = trial
    return orders


def measure(name: str, inputs: list[str], picks: list[str], orders: dict) -> dict:
    if orders.keys() != {"unguided", name, *briefs.BRIEFS} or not picks:
        raise ValueError("Provide the original order, one brief and six controls.")
    scores = {
        key: evaluate_keepers(inputs, picks, order) for key, order in orders.items()
    }
    if any(row.unscored for row in scores.values()):
        raise ValueError("All methods must account for the entire collection.")
    controls = [scores[k].hits for k in briefs.BRIEFS]
    return {
        "budget": scores[name].budget,
        "choices": len(picks),
        "unguided": scores["unguided"].hits,
        "matched": scores[name].hits,
        "unguided_to_90": scores["unguided"].min_review_for_90,
        "matched_to_90": scores[name].min_review_for_90,
        "controls": controls,
        "median": median(controls),
    }


def run(
    root: Path,
    weights: Path,
    *,
    with_vision: bool,
    freeze: bool,
    study: Study = FIRST,
) -> dict:
    orders = rank(root, weights, with_vision=with_vision, study=study)
    hashes = {name: commitment(order) for name, order in orders.items()}
    if freeze:
        return hashes
    expected = study.file("orders.json")
    method = "apple-curator" if with_vision else "curator"
    original = json.loads(expected.read_text())[method]
    captions = study.prepare(root, offline=True)
    labels = study.references(captions)
    return {
        "method": method,
        "reproduced": hashes == original,
        "projects": {
            name: measure(name, list(captions[name].values()), labels[name], order)
            for name, order in orders.items()
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument(
        "--confirmation", action="store_true", help="Use the second group of projects."
    )
    parser.add_argument(
        "--offline", action="store_true", help="Require previously downloaded sheets."
    )
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--with-vision", action="store_true")
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Print order digests without opening the selections.",
    )
    args = parser.parse_args()
    trial = CONFIRMATION if args.confirmation else FIRST
    if args.prepare:
        captions = trial.prepare(args.root, offline=args.offline)
        print({name: len(ids) for name, ids in captions.items()})
    else:
        if not args.weights:
            parser.error("Provide --weights for the local text model.")
        results = run(
            args.root,
            args.weights,
            with_vision=args.with_vision,
            freeze=args.freeze,
            study=trial,
        )
        print(json.dumps(results, indent=2))
