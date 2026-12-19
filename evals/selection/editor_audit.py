"""Check the frozen travel editor with a second edit or six new contributors."""

import argparse
import json
from pathlib import Path

from photo_score.triage.comparison import RANKERS

from .editor import audit_choices, inputs, load_trips, measure, reference
from .editor_albums import ROOT, folders
from .editor_gallery import album, write_gallery
from .ranking import rank_collections

METHODS = ("apple-siglip", "apple")


def run(root: Path, *, repeat: bool = False, gallery: Path | None = None) -> dict:
    trips = inputs(test=True) if repeat else load_trips(folders(audit=True))
    orders = {
        mode: rank_collections(root, trips.items(), mode, "keepers") for mode in METHODS
    }
    # Keep both methods blind to the edits until every ranking has finished.
    edits = audit_choices(repeat=repeat)
    if not trips or any(t.keys() != trips.keys() for t in (edits, *orders.values())):
        raise ValueError("Missing or unexpected trips.")
    results: dict[str, dict] = {mode: {} for mode in METHODS}
    previews = []
    for key, photos in trips.items():
        ids = [p.image_id for p in photos]
        for mode, ranking in orders.items():
            results[mode][key] = measure(ids, ranking[key], edits[key])
        if gallery:
            city, _, number = key.removeprefix("audit-").partition("-")
            title = {"ist": "Istanbul", "nyc": "New York"}[city]
            previews.append(
                album(
                    f"{title} {number}".strip(),
                    photos,
                    reference(ids, edits[key]),
                    {RANKERS[m]: ranking[key] for m, ranking in orders.items()},
                )
            )
    if gallery:
        note = (
            "A second blind editor chose ten from each original trip in a new order."
            if repeat
            else "The first editor chose ten per trip from six new photographers."
        )
        write_gallery(
            gallery,
            previews,
            f"{note} The target is nine exact matches in the first 30 on each trip.",
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=ROOT)
    parser.add_argument("--repeat", action="store_true", help="Use the second edit.")
    parser.add_argument("--gallery", type=Path, help="Write a new local HTML review.")
    args = parser.parse_args()
    args.cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    print(
        json.dumps(
            run(args.cache_dir, repeat=args.repeat, gallery=args.gallery), indent=2
        )
    )
