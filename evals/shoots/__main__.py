"""Audit one offline selection method on four separate photographer submissions."""

import argparse
import json
from pathlib import Path

from evals.selection.ranking import BACKENDS, opaque_photos, rank_collections
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import CRITERIA
from photo_score.triage.selection import KEEPER_MODES

from .prepare import SELECTION, SHOOTS, verified


def run(root: Path, backend: str, criteria: str, grouped: bool) -> dict:
    images = {
        name: opaque_photos(root / name, collection, n)
        for name, (collection, n) in SHOOTS.items()
    }
    rankings = rank_collections(root, images.items(), backend, criteria, grouped)
    labels = json.loads(verified(root / "selection.json", SELECTION))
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
    args = parser.parse_args()
    criterion = args.criteria or (
        "keepers" if args.backend in KEEPER_MODES else "portfolio"
    )
    print(
        json.dumps(
            run(args.data, args.backend, criterion, args.group_similar), indent=2
        )
    )
