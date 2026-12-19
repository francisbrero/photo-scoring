"""Replay all 40 public travel tests. Historical replays are descriptive only."""

import argparse
import json
from pathlib import Path

from photo_score.triage.comparison import ranking_name
from photo_score.triage.local import CRITERIA

from . import (
    contender_audit,
    editor,
    editor_albums,
    editor_gallery,
    expansion,
    expansion_albums,
)
from .ranking import rank_060, rank_collections


def summarize(rows: dict[str, dict]) -> dict:
    """Compare the same exact choices at each budget and keep each trip visible."""
    trips = list(rows.values())
    if not trips or any(row["unscored"] or row["reviewed"] != 30 for row in trips):
        raise ValueError("The travel replay needs complete rankings at 30%.")
    ranks = [rank for row in trips for rank in row["ranks"]]
    strongest = sum(rank <= 30 for row in trips for rank in row["ranks"][:5])
    return {
        "trips": len(trips),
        "passed": sum(row["passed"] for row in trips),
        "strongest_in_five": sum(row["five_best_in_five"] for row in trips),
        "hits_in_ten": sum(row["hits_in_ten"] for row in trips),
        "strongest_in_30": strongest,
        "hits_in_30": sum(row["hits"] for row in trips),
        "reviews_for_pooled_90": sorted(ranks)[9 * len(trips) - 1],
        "reviews_for_every_trip": max(row["ninth"] for row in trips),
        "hits_by_trip": {k: row["hits"] for k, row in rows.items()},
    }


def run(*, controls: bool = False, gallery: Path | None = None) -> dict:
    early = editor.inputs(test=True) | editor.load_trips(
        editor_albums.folders(audit=True)
    )
    root = expansion_albums.EXPANSION
    reserve = expansion_albums.manifest(reserve=True)
    latest = contender_audit.manifest()
    extra = editor.load_trips(expansion_albums.folders(root, reserve | latest))
    ids = {k: [r.image_id for r in photos] for k, photos in (early | extra).items()}
    if len(ids) != 40 or len({i for group in ids.values() for i in group}) != 4000:
        raise ValueError("Expected 40 disjoint trips of 100 distinct photos each.")

    rankings = {}
    for folder, photos in ((editor_albums.ROOT, early), (root, extra)):
        orders = contender_audit.orders(folder, None, photos)
        orders["SigLIP · 0.6.0"] = rank_060(
            folder, photos.items(), "apple-siglip", "keepers"
        )
        if controls:
            for mode in (
                "apple-highlights",
                "curator",
                "apple-curator",
                "apple-editor",
            ):
                orders[ranking_name(mode, "keepers")] = rank_collections(
                    folder, photos.items(), mode, "keepers"
                )
            for criterion in CRITERIA:
                orders[ranking_name("quick", criterion)] = rank_collections(
                    folder, photos.items(), "quick", criterion
                )
        for name, rows in orders.items():
            rankings.setdefault(name, {}).update(rows)

    first = editor.choices(test=True) | editor.audit_choices()
    edits = {k: {"primary": v} for k, v in first.items()}
    edits.update(expansion.choices(reserve=True))
    edits.update(contender_audit.answers())
    results = {}
    for name, rows in rankings.items():
        scores = expansion.evaluate(ids, rows, edits)["primary"]["trips"]
        results[name] = {
            label: summarize({k: scores[k] for k in group})
            for label, group in [
                ("all", scores),
                ("first_eight", early),
                ("trips_1_to_16", reserve),
                ("trips_17_to_32", latest),
            ]
        }
    if gallery:
        # The newest trial opens first. Keep each label consistent with its
        # individual report, and number the original eight separately.
        labels = {k: f"Original {i}" for i, k in enumerate(early, 1)}
        labels.update({k: f"Trip {int(k[1:])}" for k in extra})
        photos = early | extra
        names = sorted(rankings, key=lambda name: -results[name]["all"]["hits_in_30"])
        albums = [
            editor_gallery.album(
                labels[k],
                photos[k],
                editor.reference(ids[k], edits[k]["primary"]),
                {name: rankings[name][k] for name in names},
                preview_size=320,
            )
            for k in [*latest, *reserve, *early]
        ]
        editor_gallery.write_gallery(
            gallery,
            albums,
            "The original eight trips came first. Trips 1–16 tested version 0.6.1. "
            "Only trips 17–32 were a fresh comparison for 0.6.2. Each trip has 100 "
            "distinct photographs and ten independent AI selections, strongest five first.",
            replay=True,
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--controls",
        action="store_true",
        help="Also rank with heuristics, Travel highlights and Curator. Requires Curator.",
    )
    parser.add_argument(
        "--gallery",
        type=Path,
        help="Write a private offline comparison to a new HTML file.",
    )
    args = parser.parse_args()
    print(json.dumps(run(controls=args.controls, gallery=args.gallery), indent=2))
