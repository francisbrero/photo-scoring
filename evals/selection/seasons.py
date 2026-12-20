"""Restore the two longer-window training samples without touching a test set."""

import argparse
import json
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Check all local albums.")
    parser.add_argument("--download-from", type=Path, metavar="METADATA")
    parser.add_argument("--cache", choices=["siglip", "qwen", "scene"])
    args = parser.parse_args()
    trips, edits = training()
    print(json.dumps(scale.agreement(edits), indent=2))
    if args.verify or args.download_from or args.cache:
        prepare(trips, args.download_from, args.cache)
