"""Audit small edits separately from exact keeper recall on cached public shoots."""

import argparse
import json
from collections import Counter
from operator import mul
from pathlib import Path

from evals.selection.public import answers, inputs
from evals.shoots.projects import SHEET_STUDIES
from photo_score.storage.cache import Cache
from photo_score.triage.comparison import RANKERS, saved_scores
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.selection import saved_scene, visual_groups

METHODS = (RANKERS["apple"], RANKERS["apple-highlights"])
BUDGETS = (5, 10, 20, 30)


def count_edit(
    order: list[str],
    keepers: set[str],
    vectors: dict[str, tuple[float, ...]],
    groups: dict[str, int],
) -> dict[int, Counter]:
    """Count each extra similar frame once, regardless of earlier pair count."""
    if sorted(order) != sorted(vectors) or not keepers.issubset(order):
        raise ValueError("Both methods must rank every exposure.")
    close = set()
    for i, key in enumerate(order[: len(order) * 30 // 100]):
        if any(sum(map(mul, vectors[key], vectors[p])) >= 0.87 for p in order[:i]):
            close.add(key)
    counts = {}
    for percent in BUDGETS:
        shown = order[: len(order) * percent // 100]
        hits = len(keepers.intersection(shown))
        counts[percent] = Counter(
            shown=len(shown),
            hits=hits,
            picks=len(keepers),
            similar=len(close.intersection(shown)),
            burst_repeats=len(shown) - len({groups[k] for k in shown}),
            met=int(bool(keepers) and 10 * hits >= 9 * len(keepers)),
        )
    return counts


def audit(base: Path, studies: list[str]) -> dict:
    """Read only complete local predictions. Never pass picks to a ranker."""
    totals = {m: {p: Counter() for p in BUDGETS} for m in METHODS}
    projects = {}
    for study in studies:
        root = base / ("realcur" if study in ("dev", "holdout") else study)
        photos = inputs(root, study)
        cache = Cache(root / "eval.db")
        orders = {}
        for name, records in photos.items():
            scores = dict(saved_scores(records, cache))
            if not all(method in scores for method in METHODS):
                raise ValueError(
                    f"Run the apple-highlights benchmark for {study} first."
                )
            ids = sorted(r.image_id for r in records)
            orders[name] = {
                m: sorted(ids, key=scores[m].get, reverse=True) for m in METHODS
            }

        labels = answers(root, study)
        for name, records in photos.items():
            project = projects[f"{study}/{name}"] = {}
            groups = {
                key: i
                for i, group in enumerate(visual_groups(records, cache))
                for key in group
            }
            vectors = {}
            for r in records:
                scene = saved_scene(r.image_id, cache)
                if scene is None:
                    raise ValueError("A cached scene changed during comparison.")
                vectors[r.image_id] = scene.vector()
            for method in METHODS:
                # Report each fixed-budget test, even if a pooled average
                # would conceal a miss on a small shoot.
                report = evaluate_keepers(
                    list(vectors), labels[name], orders[name][method]
                )
                project[method] = report.model_dump(
                    exclude={"keeper_ranks", "missed_ids", "unscored_ids"}
                )
                counts = count_edit(
                    orders[name][method], set(labels[name]), vectors, groups
                )
                for percent, row in counts.items():
                    totals[method][percent].update(row)
    return {"shoots": len(projects), "methods": totals, "projects": projects}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data", type=Path, required=True, help="Parent of the study directories"
    )
    parser.add_argument(
        "--studies",
        choices=("shoots", "landscapes", *SHEET_STUDIES, "dev", "holdout"),
        nargs="+",
        required=True,
    )
    args = parser.parse_args()
    if len(set(args.studies)) < len(args.studies):
        parser.error("Choose each study only once.")
    print(json.dumps(audit(args.data, args.studies), indent=2))
