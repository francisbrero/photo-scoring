"""Compare fresh edits with the locked reference, without changing its denominator."""

import argparse
import json
from collections import Counter
from pathlib import Path

from . import editor, expansion, expansion_albums
from .ranking import rank_061, rank_collections

ORDERS = ("same", "shuffled")


def repeat_edits(
    *, second_pass: bool = False, visual: bool = False
) -> dict[str, dict[str, list[int]]]:
    if second_pass and visual:
        raise ValueError("Choose one trial.")
    if visual:
        name = "visual-repeats.json"
    else:
        name = (
            "contender-repeats.json" if second_pass else "editor-reserve-repeats.json"
        )
    edits = json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))
    for row in edits.values():
        if set(row) != set(ORDERS):
            raise ValueError("Both presentation orders are required.")
        for cells in row.values():
            _check(cells, 30)
    return edits


def _check(cells: list[int], size: int) -> None:
    if (
        not isinstance(cells, list)
        or len(cells) != size
        or any(type(i) is not int or not 1 <= i <= 100 for i in cells)
        or len(set(cells)) != size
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


def development_shortlists(*, shuffled: bool = False) -> dict[str, list[int]]:
    name = "editor-wide-shuffled.json" if shuffled else "editor-wide.json"
    file = Path(__file__).with_name(name)
    edits = json.loads(file.read_text(encoding="utf-8"))
    expected = (editor.choices().keys() | expansion.choices().keys()) - {"ams"}
    if edits.keys() != expected:
        raise ValueError("Expected exactly one shortlist per training trip.")
    for edit in edits.values():
        _check(edit, 30)
    return edits


def development_edits() -> dict[str, dict[str, list[int]]]:
    """Return both original edits for all 142 trips, including Amsterdam."""
    repeat = json.loads(
        Path(__file__).with_name("editor-repeat.json").read_text(encoding="utf-8")
    )
    targets = {
        key: {"primary": row, "repeat": repeat[key]}
        for key, row in editor.choices().items()
    } | expansion.choices()
    for pair in targets.values():
        for edit in pair.values():
            _check(edit, 10)
    return targets


def development_comparison(*, shuffled: bool = False) -> dict:
    """Compare a longer development edit with each original set of ten."""
    targets = development_edits()
    del targets["ams"]
    broad = development_shortlists(shuffled=shuffled)
    totals = {}
    for key, row in targets.items():
        for name, picks in row.items():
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


def load_study(
    root: Path, *, second_pass: bool = False, visual: bool = False
) -> tuple[dict, ...]:
    """Rank the full study before loading its original and follow-up edits."""
    from . import contender_audit, visual_audit

    if visual:
        manifest = visual_audit.manifest()
    elif second_pass:
        manifest = contender_audit.manifest()
    else:
        manifest = expansion_albums.manifest(reserve=True)
    folders = expansion_albums.folders(root, manifest)
    albums = editor.load_trips(folders)
    if visual:
        ranked = visual_audit.orders(root, visual_audit.MODEL, albums)[
            visual_audit.CANDIDATE
        ]
        original = visual_audit.answers()
    elif second_pass:
        ranked = rank_collections(root, albums.items(), "apple-siglip", "keepers")
        original = contender_audit.answers()
    else:
        ranked = rank_061(root, albums.items())
        original = expansion.choices(reserve=True)
    repeats = repeat_edits(second_pass=second_pass, visual=visual)
    if not albums or not albums.keys() == original.keys() == repeats.keys():
        raise ValueError("Incomplete travel study.")
    return manifest, albums, ranked, original, repeats


def run(*, second_pass: bool = False, visual: bool = False) -> dict:
    _, albums, ranked, original, repeats = load_study(
        expansion_albums.EXPANSION, second_pass=second_pass, visual=visual
    )
    ids = {k: [r.image_id for r in photos] for k, photos in albums.items()}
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
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--development",
        action="store_true",
        help="Compare edits on training albums only. No images required.",
    )
    mode.add_argument(
        "--development-shuffled",
        action="store_true",
        help="Evaluate the second long edit on training albums only.",
    )
    mode.add_argument(
        "--second-pass", action="store_true", help="Compare 0.6.2 on trips 17–32."
    )
    mode.add_argument(
        "--visual", action="store_true", help="Compare SigLIP + Qwen on trips 33–45."
    )
    args = parser.parse_args()
    if args.development or args.development_shuffled:
        result = development_comparison(shuffled=args.development_shuffled)
    else:
        result = run(second_pass=args.second_pass, visual=args.visual)
    print(json.dumps(result, indent=2))
