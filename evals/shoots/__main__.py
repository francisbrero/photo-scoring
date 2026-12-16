"""Audit one offline selection method on separate photographer submissions."""

import argparse
import json
from pathlib import Path

from evals.selection.public import answers, inputs
from evals.selection.ranking import BACKENDS, KEEPER_BACKENDS, rank_collections
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import CRITERIA


def run(
    root: Path, backend: str, criteria: str, grouped: bool, *, study: str = "shoots"
) -> dict:
    images = inputs(root, study)
    rankings = rank_collections(root, images.items(), backend, criteria, grouped)
    labels = answers(root, study)
    summaries = {}
    for name, records in images.items():
        metrics = evaluate_keepers(
            [r.image_id for r in records], labels[name], rankings[name]
        )
        summaries[name] = metrics.model_dump(
            exclude={"keeper_ranks", "missed_ids", "unscored_ids"}
        )
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--backend", choices=BACKENDS, required=True)
    parser.add_argument("--criteria", choices=CRITERIA)
    parser.add_argument("--group-similar", action="store_true")
    study = parser.add_mutually_exclusive_group()
    parser.set_defaults(study="shoots")
    study.add_argument(
        "--landscapes",
        action="store_const",
        dest="study",
        const="landscapes",
        help="Use the second, two-project holdout.",
    )
    study.add_argument(
        "--assignments",
        action="store_const",
        dest="study",
        const="assignments",
        help="Rank the new projects without a description.",
    )
    study.add_argument(
        "--confirmation",
        action="store_const",
        dest="study",
        const="confirmation",
        help="Rank the three confirmation projects without a description.",
    )
    study.add_argument(
        "--neighbors",
        action="store_const",
        dest="study",
        const="neighbors",
        help="Rank the independent shoots used to test comparisons between frames.",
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
                study=args.study,
            ),
            indent=2,
        )
    )
