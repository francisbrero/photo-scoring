"""Rank the unmarked photos first, then open the photographer's answer key."""

import argparse
import json
from pathlib import Path

from evals.selection.ranking import BACKENDS, KEEPER_BACKENDS, rank_opaque
from photo_score.triage.local import CRITERIA

from .measure import measure
from .prepare import COLLECTION, manifest


def run(root: Path, backend: str, criterion: str, grouped: bool) -> dict:
    order, missing = rank_opaque(root, COLLECTION, 86, backend, criterion, grouped)
    return measure(manifest()["scenes"], order, missing)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--backend", choices=BACKENDS, required=True)
    parser.add_argument("--criteria", choices=CRITERIA)
    parser.add_argument("--group-similar", action="store_true")
    args = parser.parse_args()
    criterion = args.criteria or (
        "keepers" if args.backend in KEEPER_BACKENDS else "portfolio"
    )
    print(
        json.dumps(
            run(args.data, args.backend, criterion, args.group_similar), indent=2
        )
    )
