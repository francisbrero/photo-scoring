"""Restore the two longer-window training samples without touching a test set."""

import argparse
import json
from collections import Counter
from pathlib import Path

from . import (
    contender_audit,
    coverage_audit,
    editor,
    editor_albums,
    expansion_albums,
    opening_audit,
    scale,
    supplement,
    visual_audit,
)

COUNTS = {"h": 112, "y": 112}
FITS = ("half_year", "both", "refit")


def previous() -> dict:
    return (
        editor_albums.development()
        | editor_albums.audit_trips()
        | expansion_albums.manifest()
        | expansion_albums.manifest(reserve=True)
        | supplement.manifest()
        | contender_audit.manifest()
        | visual_audit.manifest()
        | opening_audit.manifest()
        | coverage_audit.manifest()
        | scale.manifest()
    )


def validate(trips: dict[str, dict]) -> None:
    expected = {
        f"{prefix}{i:03}" for prefix, n in COUNTS.items() for i in range(1, n + 1)
    }
    if trips.keys() != expected:
        raise ValueError("Expected both complete groups of training albums.")
    earlier = previous()
    scale.validate_sources(trips, earlier)
    supplement.folds(trips)  # Reject any test region before loading photographs.


def training() -> tuple[dict, dict]:
    """Use a stable album order independent of the order in either file."""
    root = Path(__file__).parent
    trips = json.loads((root / "seasons-trips.json").read_text(encoding="utf-8"))
    validate(trips)
    edits = json.loads((root / "seasons-edits.json").read_text(encoding="utf-8"))
    supplement.validate_edits(trips, edits)
    return dict(sorted(trips.items())), {k: edits[k] for k in sorted(trips)}


def prepare(trips: dict, metadata: Path | None, model: str | None) -> None:
    root = expansion_albums.EXPANSION
    expansion_albums.prepare_albums(root, trips, metadata)
    if model is None:
        return
    if model == "siglip":
        supplement.populate_cache(root, trips)
    else:
        if model == "qwen":
            from .visual_features import prepare as encode
        elif model == "scene":
            from .scene_features import prepare as encode
        else:
            raise ValueError("Unknown image encoder.")
        encode(editor.load_trips(expansion_albums.folders(root, trips)))


def additional_edits(ranking: dict[str, list[int]]) -> dict[str, int]:
    """Sensitivity only. None of these 192 edits enter the fit or decision."""
    from . import repeatability

    panels = json.loads(
        Path(__file__).with_name("reliability-edits.json").read_text(encoding="utf-8")
    )
    if len(panels) != 16 or any(len(edits) != 12 for edits in panels.values()):
        raise ValueError("Expected twelve independent edits for each of sixteen trips.")
    counts = Counter()
    for key, edits in panels.items():
        for edit in edits:
            repeatability._check(edit, 30)
        picks = [set(edit[:10]) for edit in edits]
        selected = set(ranking[key])
        hits = [len(selected & edit) for edit in picks]
        counts.update(
            hits=sum(hits),
            edits_at_nine=sum(hit >= 9 for hit in hits),
            trips_all_at_nine=int(min(hits) >= 9),
            unanimous=len(selected & set.intersection(*picks)),
        )
    return dict(counts)


def compare_orders(orders: dict) -> dict:
    """Test a new opening and a replacement second fifteen independently."""
    from . import repeatability, validation_screen

    original = validation_screen.reference_order()
    if not isinstance(orders, dict) or orders.keys() != original.keys():
        raise ValueError("Expected exactly the 142 development trips.")
    short, full = {}, {}
    for key, pair in orders.items():
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Expected an opening and a second fifteen per trip.")
        first, last = pair
        repeatability._check(first, 10)
        repeatability._check(last, 15)
        control = original[key]
        if not set(first).issubset(control):
            raise ValueError(f"Opening changed the 30-photo set on {key}.")
        short[key] = first + [i for i in control if i not in first]
        full[key] = control[:15] + last
    return {
        "opening": validation_screen.compare(short),
        "coverage": validation_screen.compare(full),
    }


def rankings() -> dict:
    file = Path(__file__).with_name("seasons-orders.json")
    data = json.loads(file.read_text(encoding="utf-8"))
    if data.keys() != set(FITS):
        raise ValueError("Expected all three training comparisons.")
    from . import validation_screen

    original = validation_screen.reference_order()
    result = {}
    for name in FITS:
        rows = data[name]
        result[name] = compare_orders(rows)
        result[name]["additional_edits"] = additional_edits(
            {key: first[:15] + rows[key][1] for key, first in original.items()}
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Check all local albums.")
    parser.add_argument("--download-from", type=Path, metavar="METADATA")
    parser.add_argument("--cache", choices=["siglip", "qwen", "scene"])
    parser.add_argument(
        "--rankings", action="store_true", help="Check saved development rankings."
    )
    args = parser.parse_args()
    trips, edits = training()
    print(json.dumps(rankings() if args.rankings else scale.agreement(edits), indent=2))
    if args.verify or args.download_from or args.cache:
        prepare(trips, args.download_from, args.cache)
