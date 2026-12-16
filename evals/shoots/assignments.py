"""Test one independent editing brief against six mismatched descriptions."""

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from evals.selection.assets import digest
from evals.selection.ranking import opaque_photos, rank_collections
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import evaluate_keepers

from . import briefs
from .prepare import extract_sheets, verified


@dataclass(frozen=True)
class Study:
    """Keep distinct, pinned candidate sets and answer keys for each trial."""

    prefix: str
    sheets: str
    picks: str

    def file(self, suffix: str) -> Path:
        return Path(__file__).with_name(f"{self.prefix}-{suffix}")


FIRST = Study(
    "assignment",
    "97823a7cbb59fa3aaa1f746e0b15d1fbbb44c328cac921288f5cd80d062c41dd",
    "60850c40b27c28025fe200be0f05e8925431613cf1178486491c6589674ac923",
)
CONFIRMATION = Study(
    "confirmation",
    "0fffb8ad5a748e3f8b55fc095a7344e4688df425f24631a30833bf4d2c282a26",
    "6fe6897ba6bfdee57569e43d0475aa965bcb778fe245a57098c8ca154a83f117",
)


def studies(study: Study = FIRST) -> dict:
    return json.loads(verified(study.file("sheets.json"), study.sheets))


def prepare(
    root: Path, *, offline: bool, study: Study = FIRST
) -> dict[str, dict[str, str]]:
    projects = studies(study)
    pages = [page for group in projects.values() for page in group["sources"]]
    groups = {k: (v["collection"], v["count"]) for k, v in projects.items()}
    return extract_sheets(root, pages, groups, offline=offline)


def inputs(root: Path, study: Study = FIRST) -> dict[str, list[ImageRecord]]:
    return {
        name: opaque_photos(root / name, group["collection"], group["count"])
        for name, group in studies(study).items()
    }


def rank(root: Path, weights: Path, *, with_vision: bool, study: Study = FIRST) -> dict:
    """Rank the full inputs first and verify unguided orders against the app."""
    projects = studies(study)
    pool = inputs(root, study)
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


def commitment(orders: dict) -> str:
    """Publish one commitment per project without storing individual ranks."""
    return digest(json.dumps(orders, sort_keys=True, separators=(",", ":")).encode())


def references(
    captions: dict[str, dict[str, str]], study: Study = FIRST
) -> dict[str, list[str]]:
    data = verified(study.file("picks.tsv"), study.picks).decode().splitlines()
    labels = {name: [] for name in captions}
    for row in csv.DictReader(data, delimiter="\t"):
        name = row["project"]
        labels[name].append(captions[name][row["id"]])
    return labels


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
    captions = prepare(root, offline=True, study=study)
    labels = references(captions, study)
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
        captions = prepare(args.root, offline=args.offline, study=trial)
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
