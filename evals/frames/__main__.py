"""Rank the unmarked photos first, then open the photographer's answer key."""

import argparse
import json
from pathlib import Path

from evals.selection.ranking import BACKENDS, rank_collections
from photo_score.ingestion.discover import discover_images
from photo_score.triage.local import CRITERIA
from photo_score.triage.reference import collection_id
from photo_score.triage.selection import KEEPER_MODES

from .measure import measure
from .prepare import manifest

COLLECTION = "034658da30841500abfe29d18a1af57d97d8ee5d68a52a1759bc37cf534a71f1"


def run(root: Path, backend: str, criterion: str, grouped: bool) -> dict:
    photos = discover_images(root / "opaque", strict=True)
    if (
        len(photos) != 86
        or collection_id(photos) != COLLECTION
        or any(p.filename != f"{p.image_id}.jpg" for p in photos)
    ):
        raise ValueError("Prepare the exact 86 unmarked photos before ranking.")
    order = rank_collections(root, [("frames", photos)], backend, criterion, grouped)[
        "frames"
    ]
    missing = sorted({p.image_id for p in photos} - set(order))
    return measure(manifest()["scenes"], order, missing)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--backend", choices=BACKENDS, required=True)
    parser.add_argument("--criteria", choices=CRITERIA)
    parser.add_argument("--group-similar", action="store_true")
    args = parser.parse_args()
    criterion = args.criteria or (
        "keepers" if args.backend in KEEPER_MODES else "portfolio"
    )
    print(
        json.dumps(
            run(args.data, args.backend, criterion, args.group_similar), indent=2
        )
    )
