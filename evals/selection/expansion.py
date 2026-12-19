"""Replay both independent edits of the additional development trips."""

import json
from pathlib import Path

from .editor import load_trips, measure
from .expansion_albums import EXPANSION, folders, manifest
from .ranking import rank_collections


def choices(*, reserve: bool = False) -> dict[str, dict[str, list[int]]]:
    file = "editor-reserve-edits.json" if reserve else "editor-extra-edits.json"
    return json.loads(Path(__file__).with_name(file).read_text())


def evaluate(
    ids: dict[str, list[str]],
    orders: dict[str, list[str]],
    edits: dict[str, dict[str, list[int]]],
) -> dict[str, dict]:
    """Score only the original frames. Never combine edits into an easier target."""
    if not ids or not ids.keys() == orders.keys() == edits.keys():
        raise ValueError("Missing or unexpected trips.")
    labels = set(next(iter(edits.values())))
    if "primary" not in labels or any(set(row) != labels for row in edits.values()):
        raise ValueError("Missing edits.")
    results = {}
    for label in sorted(labels):
        trips = {key: measure(ids[key], orders[key], edits[key][label]) for key in ids}
        total = {
            metric: sum(row[metric] for row in trips.values())
            for metric in (
                "five_best_in_five",
                "hits_in_ten",
                "hits",
                "reviewed",
                "unscored",
                "passed",
            )
        }
        ninth = [row["ninth"] for row in trips.values()]
        total["ninth"] = None if None in ninth else sum(ninth)
        results[label] = {"total": total, "trips": trips}
    return results


def run(root: Path = EXPANSION) -> dict[str, dict]:
    trips = load_trips(folders(root, manifest()))
    orders = rank_collections(root, trips.items(), "apple-siglip", "keepers")
    ids = {k: [r.image_id for r in photos] for k, photos in trips.items()}
    return evaluate(ids, orders, choices())


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
