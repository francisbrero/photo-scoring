"""Reproduce the public travel curves for the offline selection report."""

import argparse
from pathlib import Path

from photo_score.storage.cache import Cache
from photo_score.triage.comparison import RANKERS
from photo_score.triage.selection import prioritize_groups, visual_groups

from .editor import audit_choices, choices, inputs, load_trips, reference
from .editor_albums import ROOT, folders
from .ranking import rank_collections
from .snapshot import serialize, snapshot

METHODS = ("apple-siglip", "apple-editor", "apple", "curator", "apple-highlights")


def orders(root: Path, *, include_audit: bool = False) -> dict:
    """Rank the full test split with each method before opening any edits."""
    trips = inputs(test=True)
    if include_audit:
        trips.update(load_trips(folders(audit=True)))
        ids = [p.image_id for photos in trips.values() for p in photos]
        if len(set(ids)) != len(ids):
            raise ValueError("A photo belongs to more than one test trip.")
    by_method = {
        RANKERS[mode]: rank_collections(root, trips.items(), mode, "keepers")
        for mode in METHODS
    }
    cache = Cache(root / "eval.db")
    ranked = {}
    for key, records in trips.items():
        ids = sorted(p.image_id for p in records)
        groups = visual_groups(records, cache)
        plain = {m: rows[key] for m, rows in by_method.items()}
        if any(sorted(row) != ids for row in plain.values()):
            raise ValueError(f"{key} needs a complete order for every method.")
        grouped = {m: prioritize_groups(row, groups)[0] for m, row in plain.items()}
        ranked[key] = (ids, {"plain": plain, "grouped": grouped})
    return ranked


def collect(root: Path) -> dict:
    ranked = orders(root, include_audit=True)
    labels = choices(test=True) | audit_choices()
    if ranked.keys() != labels.keys():
        raise ValueError("Missing or unexpected travel edit.")
    return {
        name: snapshot(ids, reference(ids, labels[name]), table)
        for name, (ids, table) in ranked.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    args.cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    print(serialize(collect(args.cache_dir)))
