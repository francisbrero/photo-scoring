"""Replay the region and photographer holdout with both frozen travel editors."""

import argparse
import json
from functools import partial
from pathlib import Path
from unittest.mock import patch

from photo_score.storage.cache import Cache
from photo_score.triage import _siglip_weights as released
from photo_score.triage.editor import SiglipWeights, siglip_priorities
from photo_score.triage.selection import prioritize_groups, visual_groups

from . import expansion, expansion_albums
from .editor import load_trips, reference
from .editor_gallery import album, write_gallery
from .expansion_albums import EXPANSION
from .ranking import rank_collections
from .snapshot import serialize, snapshot

EARLIER = "SigLIP · 0.6.0"
CANDIDATE = "SigLIP · Expanded training"
CONTROL = "Apple Vision"


def parameters() -> dict[str, SiglipWeights]:
    from . import _expanded_weights as w

    return {
        CANDIDATE: SiglipWeights(
            w.RATING,
            w.POOLED,
            w.BLOCK_9,
            w.BLOCK_18,
            w.VISION,
            (w.NEAR_POOLED, w.NEAR_VISION),
        ),
        EARLIER: SiglipWeights(
            released.RATING,
            released.POOLED,
            released.BLOCK_9,
            released.BLOCK_18,
            released.VISION,
        ),
    }


def orders(root: Path, trips: dict) -> dict[str, dict[str, list[str]]]:
    """Use regular app ranking with the specified weights. Share only cached inputs."""
    result = {}
    for method, weights in parameters().items():
        rank = partial(siglip_priorities, weights=weights)
        with patch("photo_score.triage.selection.siglip_priorities", rank):
            result[method] = rank_collections(
                root, trips.items(), "apple-siglip", "keepers"
            )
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
            previews.append(album(f"Trip {int(key[1:]):02}", photos, picks, plain))
    if gallery:
        write_gallery(
            gallery,
            previews,
            "Sixteen new photographers. Each trip has ten blind choices. "
            "The goal is to find nine in the first 30. A similar frame earns no credit.",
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
