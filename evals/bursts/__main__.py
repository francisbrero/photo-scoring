"""Test one pooled offline ranking against independently ranked bursts."""

import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path

from evals.selection.ranking import BACKENDS, rank_opaque
from evals.selection.series import Series, measure_series
from photo_score.triage.local import CRITERIA
from photo_score.triage.selection import KEEPER_MODES

SIZES = {"dev": 195, "test": 494}


def measure(scenes: list[dict], order: list[str], unscored: list[str]) -> dict:
    """Rank 1 is best. Missing frames receive no credit in pair comparisons."""
    series = []
    for scene in scenes:
        rows = scene["candidates"]
        ranks = [row["rank"] for row in rows]
        if (
            len(rows) < 2
            or any(type(rank) is not int for rank in ranks)
            or sorted(ranks) != list(range(1, len(rows) + 1))
        ):
            raise ValueError("A series needs a strict rank for every frame.")
        ids = [row["id"] for row in sorted(rows, key=lambda x: x["rank"])]
        series.append(Series(scene["scene"], ids, ids[:1]))

    report = measure_series(series, order, unscored)
    positions = {key: ix for ix, key in enumerate(order)}
    correct = pairs = 0
    for s in series:
        for a, b in combinations(s.frames, 2):
            pairs += 1
            if a in positions and b in positions and positions[a] < positions[b]:
                correct += 1
    winners = report.pop("single_choice_by_scene")
    report.update(
        weighted_best=sum(len(s.frames) for s in series if winners[s.name])
        / report["total"],
        pairs=pairs,
        correctly_ordered_pairs=correct,
        random_first_expected=sum(1 / len(s.frames) for s in series),
    )
    return report


def run(
    root: Path,
    split: str,
    backend: str,
    criterion: str,
    grouped: bool,
) -> dict:
    from .prepare import COLLECTION_IDS, REFERENCE_SHA256

    order, missing = rank_opaque(
        root, COLLECTION_IDS[split], SIZES[split], backend, criterion, grouped
    )
    labels = (root / "private" / "reference.json").read_bytes()
    if hashlib.sha256(labels).hexdigest() != REFERENCE_SHA256[split]:
        raise ValueError("The reference file does not match this split.")
    return measure(json.loads(labels)["scenes"], order, missing)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--split", choices=SIZES, default="dev")
    parser.add_argument("--backend", choices=BACKENDS, required=True)
    parser.add_argument("--criteria", choices=CRITERIA)
    parser.add_argument("--group-similar", action="store_true")
    args = parser.parse_args()
    criterion = args.criteria or (
        "keepers" if args.backend in KEEPER_MODES else "portfolio"
    )
    print(
        json.dumps(
            run(args.data, args.split, args.backend, criterion, args.group_similar),
            indent=2,
        )
    )
