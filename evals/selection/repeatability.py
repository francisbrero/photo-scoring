"""Compare fresh edits with the locked reference, without changing its denominator."""

import argparse
import json
from collections import Counter
from pathlib import Path

from . import editor, expansion, expansion_albums
from .ranking import rank_collections

ORDERS = ("same", "shuffled")


def repeat_edits() -> dict[str, dict[str, list[int]]]:
    file = Path(__file__).with_name("editor-reserve-repeats.json")
    return json.loads(file.read_text(encoding="utf-8"))


def _check(cells: list[int], size: int) -> None:
    if (
        len(cells) != size
        or len(set(cells)) != size
        or any(type(i) is not int or not 1 <= i <= 100 for i in cells)
    ):
        raise ValueError(f"Expected {size} distinct positions from 1 to 100.")


def compare(
    original: list[int], repeats: dict[str, list[int]], ranks: list[int]
) -> dict:
    """The first ten in each repeat were locked before adding twenty more."""
    _check(original, 10)
    _check(ranks, 10)
    if set(repeats) != set(ORDERS):
        raise ValueError("Both presentation orders are required.")
    picks = set(original)
    found = {i for i, rank in zip(original, ranks, strict=True) if rank <= 30}
    common = picks.copy()
    result = {}
    for key in ORDERS:
        edit = repeats[key]
        _check(edit, 30)
        shared = picks.intersection(edit[:10])
        common &= shared
        hits = len(picks.intersection(edit))
        result[key] = {
            "best_five": len(set(original[:5]).intersection(edit[:5])),
            "shared_ten": len(shared),
            "hits": hits,
            "passed": hits >= 9,
            "app_found_shared": len(found & shared),
            "app_found_other": len(found - shared),
            "app_only": len(found.difference(edit)),
            "repeat_only": hits - len(found.intersection(edit)),
        }
    result["unanimous"] = {"picks": len(common), "app_found": len(found & common)}
    return result


def development_shortlists() -> dict[str, list[int]]:
    file = Path(__file__).with_name("editor-wide.json")
    edits = json.loads(file.read_text(encoding="utf-8"))
    expected = (editor.choices().keys() | expansion.choices().keys()) - {"ams"}
    if edits.keys() != expected:
        raise ValueError("Expected exactly one shortlist per training trip.")
    for edit in edits.values():
        _check(edit, 30)
    return edits


def development_comparison() -> dict:
    """Compare the third development edit to each of the two prior edits."""
    repeat = json.loads(
        Path(__file__).with_name("editor-repeat.json").read_text(encoding="utf-8")
    )
    targets = {
        key: {"primary": row, "repeat": repeat[key]}
        for key, row in editor.choices().items()
        if key != "ams"
    } | expansion.choices()
    broad = development_shortlists()
    totals = {}
    for key, row in targets.items():
        for name, picks in row.items():
            _check(picks, 10)
            metrics = totals.setdefault(name, Counter())
            for n in (5, 10, 30):
                hits = len(set(broad[key][:n]).intersection(picks[:n]))
                metrics[f"hits_at_{n}"] += hits
                if n == 30:
                    metrics["passed"] += hits >= 9
    return {"trips": len(broad), "totals": totals}


def app_comparison(ids: dict, ranked: dict, original: dict, repeats: dict) -> dict:
    """Use one unmodified order against each editor's own first ten."""
    edits = {
        key: row | {name: cells[:10] for name, cells in repeats[key].items()}
        for key, row in original.items()
    }
    return expansion.evaluate(ids, ranked, edits)


def run() -> dict:
    root = expansion_albums.EXPANSION
    folders = expansion_albums.folders(root, expansion_albums.manifest(reserve=True))
    albums = editor.load_trips(folders)
    ranked = rank_collections(root, albums.items(), "apple-siglip", "keepers")
    ids = {k: [r.image_id for r in photos] for k, photos in albums.items()}
    original = expansion.choices(reserve=True)
    repeats = repeat_edits()
    if not ids or ids.keys() != original.keys() or ids.keys() != repeats.keys():
        raise ValueError("Incomplete travel study.")
    comparisons = app_comparison(ids, ranked, original, repeats)
    scores = comparisons["primary"]["trips"]
    trips = {
        key: compare(original[key]["primary"], repeats[key], row["ranks"])
        for key, row in scores.items()
    }
    total = {
        group: {
            metric: sum(row[group][metric] for row in trips.values())
            for metric in fields
        }
        for group, fields in next(iter(trips.values())).items()
    }
    return {
        "total": total,
        "trips": trips,
        "app_against_each": {k: v["total"] for k, v in comparisons.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--development",
        action="store_true",
        help="Compare edits on training albums only. No images required.",
    )
    args = parser.parse_args()
    print(json.dumps(development_comparison() if args.development else run(), indent=2))
