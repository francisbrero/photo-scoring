"""Audit one offline selection method on separate photographer submissions."""

import argparse
import json
from pathlib import Path

from evals.selection.ranking import (
    BACKENDS,
    KEEPER_BACKENDS,
    opaque_photos,
    rank_collections,
)
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import CRITERIA

from . import landscapes
from .prepare import SELECTION, SHOOTS, verified


def run(
    root: Path, backend: str, criteria: str, grouped: bool, *, second: bool = False
) -> dict:
    studies = landscapes.PROJECTS if second else SHOOTS
    images = {
        name: opaque_photos(root / name, collection, n)
        for name, (collection, n) in studies.items()
    }
    rankings = rank_collections(root, images.items(), backend, criteria, grouped)
    digest = landscapes.SELECTION if second else SELECTION
    labels = json.loads(verified(root / "selection.json", digest))
    summaries = {}
    for name, records in images.items():
        metrics = evaluate_keepers(
            [r.image_id for r in records], labels[name], rankings[name]
        )
        summaries[name] = metrics.model_dump(exclude={"missed_ids", "unscored_ids"})
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--backend", choices=BACKENDS, required=True)
    parser.add_argument("--criteria", choices=CRITERIA)
    parser.add_argument("--group-similar", action="store_true")
    parser.add_argument(
        "--landscapes", action="store_true", help="Use the second, two-project holdout."
    )
    args = parser.parse_args()
    criterion = args.criteria or (
        "keepers" if args.backend in KEEPER_BACKENDS else "portfolio"
    )
    print(
        json.dumps(
            run(
                args.data,
                args.backend,
                criterion,
                args.group_similar,
                second=args.landscapes,
            ),
            indent=2,
        )
    )
