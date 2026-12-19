"""Replay the region and photographer holdout with both frozen travel editors."""

import argparse
import json
from pathlib import Path

from photo_score.storage.cache import Cache
from photo_score.triage.editor import SiglipWeights
from photo_score.triage.selection import prioritize_groups, visual_groups

from . import expansion, expansion_albums
from .editor import load_trips, reference
from .editor_gallery import album, write_gallery
from .expansion_albums import EXPANSION
from .ranking import original_siglip, rank_collections
from .repeatability import repeat_edits
from .snapshot import serialize, snapshot

EARLIER = "SigLIP · 0.6.0"
CANDIDATE = "SigLIP · Expanded training"
CONTROL = "Apple Vision"


def parameters() -> dict[str, SiglipWeights | None]:
    # The candidate is now the app default. Check it through the production path.
    return {CANDIDATE: None, EARLIER: original_siglip()}


def orders(root: Path, trips: dict) -> dict[str, dict[str, list[str]]]:
    """Use regular app ranking with the specified weights. Share only cached inputs."""
    result = {
        method: rank_collections(
            root, trips.items(), "apple-siglip", "keepers", siglip_weights=weights
        )
        for method, weights in parameters().items()
    }
    result[CONTROL] = rank_collections(root, trips.items(), "apple", "keepers")
    return result


def run(
    root: Path = EXPANSION, *, curves: bool = False, gallery: Path | None = None
) -> dict:
    reserve = expansion_albums.manifest(reserve=True)
    trips = load_trips(expansion_albums.folders(root, reserve))
    ids = {k: [r.image_id for r in photos] for k, photos in trips.items()}
    ranked = orders(root, trips)
    # No answer key may influence a method or the selection of test albums.
    edits = expansion.choices(reserve=True)
    scores = {
        label: expansion.evaluate(ids, rows, edits)["primary"]
        for label, rows in ranked.items()
    }
    if not curves and not gallery:
        return scores
    previews = []
    summary = {}
    repeats = repeat_edits() if gallery else {}
    cache = Cache(root / "eval.db")
    for key, photos in trips.items():
        picks = reference(ids[key], edits[key]["primary"])
        plain = {m: rows[key] for m, rows in ranked.items()}
        if any(set(order) != set(ids[key]) for order in plain.values()):
            raise ValueError(f"{key} needs a complete ranking for visual comparisons.")
        if curves:
            groups = visual_groups(photos, cache)
            grouped = {
                m: prioritize_groups(order, groups)[0] for m, order in plain.items()
            }
            summary[key] = snapshot(
                ids[key], picks, {"plain": plain, "grouped": grouped}
            )
        if gallery:
            previews.append(
                album(
                    f"Trip {int(key[1:]):02}",
                    photos,
                    picks,
                    plain,
                    repeats={
                        name: reference(ids[key], row[:10])
                        for name, row in repeats[key].items()
                    },
                )
            )
    if gallery:
        write_gallery(
            gallery,
            previews,
            "The original edit is the test. Two independent AI editors repeated the "
            "exercise, one with the same photo order and one with shuffled photos. "
            "Changing the editor leaves the app's ranking unchanged.",
        )
    return summary if curves else scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--curves", action="store_true", help="Export offline report counts."
    )
    parser.add_argument("--gallery", type=Path, help="Create a new local HTML review.")
    args = parser.parse_args()
    output = run(curves=args.curves, gallery=args.gallery)
    print(serialize(output) if args.curves else json.dumps(output, indent=2))
