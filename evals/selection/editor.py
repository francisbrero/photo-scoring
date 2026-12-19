"""Replay a blind travel edit against one offline, ungrouped app ranking."""

import argparse
import json
from pathlib import Path

from photo_score.ingestion.discover import discover_images
from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.selection import KEEPER_MODES

from .albums import BLIND, verify
from .editor_albums import ROOT, folders
from .ranking import rank_collections


def load_trips(targets: dict[str, tuple[Path, str]]) -> dict[str, list[ImageRecord]]:
    result = {}
    seen = set()
    for name, (directory, digest) in targets.items():
        verify(directory, digest)
        photos = discover_images(directory, strict=True)
        ids = {p.image_id for p in photos}
        if seen & ids:
            raise ValueError("A photo belongs to more than one trip.")
        seen.update(ids)
        result[name] = photos
    return result


def inputs(test: bool = False) -> dict[str, list[ImageRecord]]:
    if not test:
        return load_trips(folders())
    targets = {}
    for key, city in (("ist", "Istanbul"), ("nyc", "New York")):
        folder, digest = BLIND[city]
        targets[key] = (Path("calibration_photos") / folder, digest)
    return load_trips(targets)


def choices(test: bool = False) -> dict[str, list[int]]:
    filename = "editor-test.json" if test else "editor-choices.json"
    return json.loads(Path(__file__).with_name(filename).read_text())


def audit_choices(*, repeat: bool = False) -> dict[str, list[int]]:
    filename = "editor-test-repeat.json" if repeat else "editor-audit-choices.json"
    return json.loads(Path(__file__).with_name(filename).read_text())


def reference(ids: list[str], numbers: list[int]) -> list[str]:
    if len(set(ids)) != 100 or len(ids) != 100:
        raise ValueError("A trip must contain 100 distinct frames.")
    if (
        len(numbers) != 10
        or any(type(i) is not int or not 1 <= i <= 100 for i in numbers)
        or len(set(numbers)) != 10
    ):
        raise ValueError("A blind edit must contain ten distinct cells from 1 to 100.")
    ordered = sorted(ids)
    return [ordered[i - 1] for i in numbers]


def measure(ids: list[str], order: list[str], numbers: list[int]) -> dict:
    key = reference(ids, numbers)
    outcome = evaluate_keepers(ids, key, order)
    return {
        "five_best_in_five": len(set(key[:5]).intersection(order[:5])),
        "hits_in_ten": len(set(key).intersection(order[:10])),
        "hits": outcome.hits,
        "reviewed": outcome.reviewed,
        "recall": outcome.recall,
        "precision": outcome.precision,
        "ninth": outcome.min_review_for_90,
        "unscored": outcome.unscored,
        "ranks": [outcome.keeper_ranks[k] for k in key],
        "passed": outcome.passed,
    }


def run(root: Path, backend: str, *, test: bool) -> dict:
    trips = inputs(test)
    # Rank the entire split before opening any answers. One prefix per trip.
    orders = rank_collections(root, trips.items(), backend, "keepers")
    edits = choices(test)
    if not trips or trips.keys() != orders.keys() or trips.keys() != edits.keys():
        raise ValueError("Missing or unexpected trips.")
    results = {
        name: measure([p.image_id for p in photos], orders[name], edits[name])
        for name, photos in trips.items()
    }
    return {
        "split": "test" if test else "development",
        "backend": backend,
        "trips": results,
        "all_passed": all(row["passed"] for row in results.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=KEEPER_MODES, required=True)
    parser.add_argument("--cache-dir", type=Path, default=ROOT)
    parser.add_argument(
        "--test", action="store_true", help="Use the frozen test trips."
    )
    args = parser.parse_args()
    args.cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    print(json.dumps(run(args.cache_dir, args.backend, test=args.test), indent=2))
