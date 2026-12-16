"""Audit an existing display order. Does not read images or run a ranker."""

import argparse
import json
from pathlib import Path

from evals.selection.series import Series, measure_series

from .prepare import manifest


def measure(scenes: list[dict], order: list[str], unscored: list[str]) -> dict:
    """Compare with the photographer's one-based contact sheet positions."""
    series = []
    for scene in scenes:
        ids = [row["id"] for row in scene["candidates"]]
        choices = [ids[k - 1] for k in scene["marked"]]
        series.append(Series(scene["scene"], ids, choices))
    return measure_series(series, order, unscored)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("order", type=Path, help="Full JSON list of opaque photo IDs")
    parser.add_argument("--unscored", type=Path, help="JSON list of missing IDs")
    args = parser.parse_args()
    order = json.loads(args.order.read_text())
    missing = json.loads(args.unscored.read_text()) if args.unscored else []
    print(json.dumps(measure(manifest()["scenes"], order, missing), indent=2))
