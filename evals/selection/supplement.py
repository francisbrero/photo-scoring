"""Restore and validate training-only trips without changing the validation sample."""

import argparse
import json
from pathlib import Path

from . import editor, expansion_albums
from .repeatability import _check


def manifest() -> dict[str, dict]:
    return json.loads(Path(__file__).with_name("training-trips.json").read_text())


def choices() -> dict[str, dict[str, list[int]]]:
    edits = json.loads(Path(__file__).with_name("training-edits.json").read_text())
    if not edits or edits.keys() != manifest().keys():
        raise ValueError("Incomplete training edits.")
    for row in edits.values():
        if set(row) != {"primary", "repeat"}:
            raise ValueError("Two independent edits are required.")
        for cells in row.values():
            _check(cells, 30)
    return edits


def folds(trips: dict[str, dict]) -> dict[str, int]:
    """Withhold all contributors in a region when its validation trip is held out."""
    development = expansion_albums.manifest()
    regions = {
        row["region"]: i % 5
        for i, row in enumerate(development.values(), start=len(editor.choices()))
    }
    result = {}
    for key, row in trips.items():
        region = row["region"]
        if not int(region[:8], 16) % 5:
            raise ValueError("Reserve regions cannot be used for training.")
        result[key] = regions.get(region, int(region[8:16], 16) % 5)
    return result


def agreement(edits: dict[str, dict[str, list[int]]]) -> dict[str, int]:
    """Describe repeatability without consulting the rankings."""
    pairs = [(r["primary"], r["repeat"]) for r in edits.values()]

    def count(left: int, right: int) -> int:
        return sum(len(set(a[:left]).intersection(b[:right])) for a, b in pairs)

    return {
        "trips": len(edits),
        "shared_five": count(5, 5),
        "shared_ten": count(10, 10),
        "shared_thirty": count(30, 30),
        "primary_ten_in_repeat_thirty": count(10, 30),
        "repeat_ten_in_primary_thirty": count(30, 10),
    }


def populate_cache(root: Path, trips: dict[str, dict]) -> None:
    from .ranking import rank_collections

    photos = editor.load_trips(expansion_albums.folders(root, trips))
    rankings = rank_collections(root, photos.items(), "apple-siglip", "keepers")
    for key, group in photos.items():
        if sorted(rankings[key]) != sorted(p.image_id for p in group):
            raise ValueError(f"Incomplete local features for {key}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download-from", type=Path, metavar="METADATA")
    parser.add_argument(
        "--cache", action="store_true", help="Run offline SigLIP with Apple Vision."
    )
    args = parser.parse_args()
    root = expansion_albums.EXPANSION
    trips = manifest()
    folds(trips)
    print(json.dumps(agreement(choices()), indent=2))
    expansion_albums.prepare_albums(root, trips, args.download_from)
    if args.cache:
        populate_cache(root, trips)
