"""Reproduce the training-only 90-day sample without changing any test cohort."""

import argparse
import json
import re
from pathlib import Path

from . import (
    contender_audit,
    editor,
    editor_albums,
    expansion,
    expansion_albums,
    supplement,
    visual_audit,
)
from .albums import BLIND


def manifest() -> dict[str, dict]:
    source = Path(__file__).with_name("scale-trips.json")
    rows = json.loads(source.read_text(encoding="utf-8"))
    validate(rows)
    return dict(sorted(rows.items()))


def validate(rows: dict[str, dict]) -> None:
    if not 0 < len(rows) <= 192 or set(rows) != {
        f"v{i:03}" for i in range(1, len(rows) + 1)
    }:
        raise ValueError("Expected the first complete training trips in sample order.")
    prior = (
        editor_albums.development()
        | editor_albums.audit_trips()
        | expansion_albums.manifest()
        | expansion_albums.manifest(reserve=True)
        | supplement.manifest()
        | contender_audit.manifest()
        | visual_audit.manifest()
    )
    validate_sources(rows, prior)
    supplement.folds(rows)  # Reject reserve regions before reading any image.


def validate_sources(rows: dict[str, dict], prior: dict[str, dict]) -> None:
    """Keep the 90-day training and test samples disjoint by owner and photo."""
    credits = {row["credit"] for row in prior.values()}
    digests = {row["collection"] for row in prior.values()}
    digests.update(digest for _, digest in BLIND.values())
    indices = {i for row in prior.values() for i in row.get("rows", ())}
    for row in rows.values():
        if not all(
            re.fullmatch(r"[a-f0-9]{64}", row[k]) for k in ("collection", "region")
        ):
            raise ValueError("Expected collection and region digests.")
        if row["license"] not in editor_albums.LICENSES.values():
            raise ValueError("Expected a CC BY or CC BY-SA album.")
        if row["credit"] in credits or row["collection"] in digests:
            raise ValueError("Expected a new contributor and collection on every trip.")
        if (
            len(row["rows"]) != 100
            or len(set(row["rows"])) != 100
            or not indices.isdisjoint(row["rows"])
            or any(type(i) is not int or not 0 <= i < 14_825_233 for i in row["rows"])
        ):
            raise ValueError("Expected 100 unused source rows per trip.")
        credits.add(row["credit"])
        digests.add(row["collection"])
        indices.update(row["rows"])


def training(count: int | None = None) -> tuple[dict, dict]:
    trips = manifest()
    source = Path(__file__).with_name("scale-edits.json")
    edits = json.loads(source.read_text(encoding="utf-8"))
    supplement.validate_edits(trips, edits)
    if count is not None and (type(count) is not int or not 0 < count <= len(trips)):
        raise ValueError(f"Choose between 1 and {len(trips)} extra training trips.")
    selected = list(trips)[:count]
    return ({k: trips[k] for k in selected}, {k: edits[k] for k in selected})


def agreement(edits: dict) -> dict[str, int]:
    """Keep the per-trip goal separate from pooled overlap between editors."""
    counts = supplement.agreement(edits)
    for target, reviewer in (("primary", "repeat"), ("repeat", "primary")):
        counts[f"{target}_trips_with_nine_in_{reviewer}"] = sum(
            len(set(r[target][:10]).intersection(r[reviewer])) >= 9
            for r in edits.values()
        )
    return counts


def replay(root: Path, albums: dict, edits: dict) -> dict:
    """Evaluate the frozen rankings once per album against both ten-photo edits."""
    supplement.validate_edits(albums, edits)
    trips = editor.load_trips(expansion_albums.folders(root, albums))
    orders = visual_audit.orders(root, visual_audit.MODEL, trips)
    ids = {k: [image.image_id for image in photos] for k, photos in trips.items()}
    picks = {
        k: {label: sequence[:10] for label, sequence in pair.items()}
        for k, pair in edits.items()
    }
    return {
        method: expansion.evaluate(ids, rows, picks) for method, rows in orders.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, help="Use only this many training trips.")
    parser.add_argument("--download-from", type=Path, metavar="METADATA")
    parser.add_argument(
        "--replay",
        action="store_true",
        help="Check the released rankings on these training trips without fitting.",
    )
    parser.add_argument(
        "--cache", choices=["siglip", "qwen"], help="Prepare one local feature cache."
    )
    args = parser.parse_args()
    root = expansion_albums.EXPANSION
    albums, edits = training(args.count)
    print(json.dumps(agreement(edits), indent=2))
    expansion_albums.prepare_albums(root, albums, args.download_from)
    if args.cache == "siglip":
        supplement.populate_cache(root, albums)
    if args.cache == "qwen":
        from . import visual_features

        visual_features.prepare(
            editor.load_trips(expansion_albums.folders(root, albums))
        )
    if args.replay:
        results = replay(root, albums, edits)
        print(
            json.dumps(
                {
                    method: {key: data["total"] for key, data in comparisons.items()}
                    for method, comparisons in results.items()
                },
                indent=2,
            )
        )
