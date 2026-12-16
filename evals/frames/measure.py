"""Audit an existing display order. Does not read images or run a ranker."""

import argparse
import json
from pathlib import Path

from photo_score.triage.keepers import evaluate_keepers

from .prepare import manifest


def measure(scenes: list[dict], order: list[str], unscored: list[str]) -> dict:
    """Use one pooled order for both recovery and the per-scene checks."""
    if not all(
        isinstance(values, list) and all(isinstance(v, str) for v in values)
        for values in (order, unscored)
    ):
        raise ValueError("Provide two lists of image IDs")
    all_ids = {row["id"] for scene in scenes for row in scene["candidates"]}
    supplied = order + unscored
    if len(set(supplied)) != len(supplied) or set(supplied) != all_ids:
        raise ValueError("Supply each photo once, either ranked or explicitly unscored")
    picks = set()
    first_pick = {}
    for scene in scenes:
        ids = [row["id"] for row in scene["candidates"]]
        marked = {ids[k - 1] for k in scene["marked"]}
        picks.update(marked)
        if len(marked) == 1:
            first = next((key for key in order if key in ids), None)
            first_pick[scene["scene"]] = first in marked
    metrics = evaluate_keepers(sorted(all_ids), sorted(picks), order)
    return {
        "total": len(all_ids),
        "budget": metrics.budget,
        "reviewed": metrics.reviewed,
        "unscored": len(unscored),
        "hits": metrics.hits,
        "marked": len(picks),
        "recall": metrics.recall,
        "to_90": metrics.min_review_for_90,
        "single_choice_hits": sum(first_pick.values()),
        "single_choice_scenes": len(first_pick),
        "single_choice_by_scene": first_pick,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("order", type=Path, help="Full JSON list of opaque photo IDs")
    parser.add_argument("--unscored", type=Path, help="JSON list of missing IDs")
    args = parser.parse_args()
    order = json.loads(args.order.read_text())
    missing = json.loads(args.unscored.read_text()) if args.unscored else []
    print(json.dumps(measure(manifest()["scenes"], order, missing), indent=2))
