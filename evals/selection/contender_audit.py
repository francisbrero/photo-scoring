"""Compare the frozen second pass against 0.6.1 on new photographers."""

import argparse
import json
from pathlib import Path

from photo_score.storage.cache import Cache
from photo_score.triage.selection import prioritize_groups, visual_groups

from . import editor, expansion, expansion_albums
from .editor_gallery import album, write_gallery
from .expansion_albums import EXPANSION
from .ranking import rank_061, rank_collections
from .repeatability import repeat_edits
from .snapshot import serialize, travel_snapshot

BASELINE = "SigLIP · 0.6.1"
CANDIDATE = "SigLIP · Second pass"
CONTROL = "Apple Vision"


def manifest() -> dict:
    file = Path(__file__).with_name("contender-trips.json")
    return json.loads(file.read_text(encoding="utf-8"))


def answers() -> dict:
    file = Path(__file__).with_name("contender-edits.json")
    return json.loads(file.read_text(encoding="utf-8"))


def decision(
    scores: dict, *, baseline: str = BASELINE, candidate: str = CANDIDATE
) -> bool:
    """Compare only the locked primary edit at the original budgets."""
    a, b = [scores[k]["total"] for k in (baseline, candidate)]
    return (
        b["hits"] > a["hits"]
        and not b["unscored"]
        and a["reviewed"] == b["reviewed"]
        and all(b[k] >= a[k] for k in ("passed", "five_best_in_five", "hits_in_ten"))
    )


def orders(root: Path, model: Path | None, trips: dict) -> dict:
    released = rank_061(root, trips.items())
    other = rank_collections(root, trips.items(), "apple", "keepers")
    if model is None:
        second = rank_collections(root, trips.items(), "apple-siglip", "keepers")
    else:
        second = research_orders(root, model, trips)
    return {BASELINE: released, CANDIDATE: second, CONTROL: other}


def research_orders(root: Path, model: Path, trips: dict) -> dict:
    """Reproduce the original SciPy calculation from the exact same cache."""
    from .contenders import Album, Model
    from .fit_editor import cached_album

    candidate = Model.load(model)
    cache = Cache(root / "eval.db")
    second = {}
    for key, images in trips.items():
        ids = sorted(photo.image_id for photo in images)
        pair = cached_album(cache, ids, key, use_siglip=True)
        second[key] = candidate.order(Album.from_cache(*pair))
    return second


def curves(root: Path, trips: dict, ranked: dict, edits: dict) -> dict:
    """Store coverage counts in the original comparison order, without images."""
    cache = Cache(root / "eval.db")
    summary = {}
    for key, photos in trips.items():
        ids = sorted(p.image_id for p in photos)
        picks = editor.reference(ids, edits[key]["primary"])
        plain = {m: rows[key] for m, rows in ranked.items()}
        groups = visual_groups(photos, cache)
        grouped = {m: prioritize_groups(order, groups)[0] for m, order in plain.items()}
        summary[key] = travel_snapshot(ids, picks, {"plain": plain, "grouped": grouped})
    return summary


def run(
    root: Path = EXPANSION,
    model: Path | None = None,
    gallery: Path | None = None,
    *,
    report: bool = False,
) -> dict:
    trips = editor.load_trips(expansion_albums.folders(root, manifest()))
    ranked = orders(root, model, trips)
    edits = answers()
    ids = {k: [r.image_id for r in photos] for k, photos in trips.items()}
    scores = {
        label: expansion.evaluate(ids, rows, edits)["primary"]
        for label, rows in ranked.items()
    }
    if report:
        return curves(root, trips, ranked, edits)
    if gallery:
        repeats = repeat_edits(second_pass=True)
        previews = []
        for key, photos in trips.items():
            first = editor.reference(ids[key], edits[key]["primary"])
            by_method = {m: ranked[m][key] for m in (CANDIDATE, BASELINE, CONTROL)}
            previews.append(
                album(
                    f"Trip {int(key[1:]):02}",
                    photos,
                    first,
                    by_method,
                    repeats={
                        label: editor.reference(ids[key], cells[:10])
                        for label, cells in repeats[key].items()
                    },
                )
            )
        write_gallery(
            gallery,
            previews,
            "The assistant chose ten photos per trip before ranking. The second pass is "
            "Travel editor · SigLIP in 0.6.2. The goal is nine exact matches in the "
            "first 30 on every trip. Two repeat edits show how the reference can vary.",
        )
    return {"passed_release_checks": decision(scores), "scores": scores}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument(
        "--curves", action="store_true", help="Export offline report counts."
    )
    mode.add_argument("--export-picks", action="store_true")
    mode.add_argument("--download-from", type=Path)
    mode.add_argument("--gallery", type=Path)
    parser.add_argument(
        "--model",
        type=Path,
        help="Replay the original study using this NumPy archive and SciPy.",
    )
    args = parser.parse_args()
    if args.export_picks:
        expansion_albums.copy_picks(
            EXPANSION, manifest(), answers(), EXPANSION / "next-keepers"
        )
    elif args.verify or args.download_from:
        expansion_albums.prepare_albums(EXPANSION, manifest(), args.download_from)
    elif args.curves:
        print(serialize(run(model=args.model, report=True)))
    else:
        print(json.dumps(run(model=args.model, gallery=args.gallery), indent=2))
