"""Compare the frozen visual model with Photo Scorer 0.6.2 on new trips."""

import argparse
import json
from pathlib import Path

from photo_score.storage.cache import Cache
from photo_score.triage.second_pass import VISUAL_WEIGHTS

from . import (
    contender_audit,
    editor,
    editor_albums,
    expansion,
    expansion_albums,
    supplement,
)
from .albums import BLIND
from .editor_gallery import album, write_gallery
from .expansion_albums import EXPANSION
from .ranking import rank_collections
from .repeatability import repeat_edits
from .snapshot import serialize

BASELINE = "SigLIP · 0.6.2"
CANDIDATE = "SigLIP + Qwen"
CONTROL = "Apple Vision"
MODEL = VISUAL_WEIGHTS


def manifest() -> dict:
    file = Path(__file__).with_name("visual-trips.json")
    rows = json.loads(file.read_text(encoding="utf-8"))
    names = {f"z{i:03}" for i in range(33, 33 + len(rows))}
    if not 0 < len(rows) <= 16 or names != rows.keys():
        raise ValueError("Invalid reserve albums for the visual experiment.")

    development = expansion_albums.manifest() | supplement.manifest()
    earlier = (
        editor_albums.development()
        | editor_albums.audit_trips()
        | development
        | expansion_albums.manifest(reserve=True)
        | contender_audit.manifest()
    )
    contributors = {row["credit"] for row in earlier.values()}
    collections = {row["collection"] for row in earlier.values()}
    collections.update(digest for _, digest in BLIND.values())
    indices = {i for row in earlier.values() for i in row.get("rows", ())}
    # A previous test may share a reserve region with one new contributor.
    regions = {row["region"] for row in development.values()}
    for row in rows.values():
        region = row["region"]
        if region in regions or int(region[:8], 16) % 5:
            raise ValueError("Expected distinct reserve regions in this trial.")
        if row["credit"] in contributors or row["collection"] in collections:
            raise ValueError("Each visual trip needs a new contributor and collection.")
        sources = set(row["rows"])
        if len(row["rows"]) != 100 or len(sources) != 100 or sources & indices:
            raise ValueError("Each visual trip needs 100 distinct, unused source rows.")
        regions.add(region)
        contributors.add(row["credit"])
        collections.add(row["collection"])
        indices.update(sources)
    return rows


def answers() -> dict:
    file = Path(__file__).with_name("visual-edits.json")
    return json.loads(file.read_text(encoding="utf-8"))


def orders(root: Path, model: Path, trips: dict) -> dict:
    """Rank the photos without passing in any reference choices."""
    released = rank_collections(root, trips.items(), "apple-siglip", "keepers")
    other = rank_collections(root, trips.items(), "apple", "keepers")
    rankings = visual_order(root, model, trips)
    return {CANDIDATE: rankings, BASELINE: released, CONTROL: other}


def visual_order(root: Path, model: Path, trips: dict) -> dict:
    """Reuse the SigLIP and scene features from the baseline run."""
    from . import visual_features as vf
    from .contenders import Album
    from .fit_editor import cached_album
    from .visual_edit import VisualEdit

    candidate = VisualEdit.load(model)
    vf.prepare(trips)
    cache = Cache(root / "eval.db")
    rankings = {}
    for key, images in trips.items():
        ids = sorted(photo.image_id for photo in images)
        pair = cached_album(cache, ids, key, use_siglip=True)
        views = vf.read(vf.ROOT / vf.REVISION / "features" / f"{key}.npz", ids)
        rankings[key] = candidate.order(Album.from_cache(*pair), views)
    return rankings


def run(
    root: Path = EXPANSION,
    model: Path = MODEL,
    gallery: Path | None = None,
    *,
    report: bool = False,
) -> dict:
    trips = editor.load_trips(expansion_albums.folders(root, manifest()))
    ranked = orders(root, model, trips)
    edits = answers()
    if trips.keys() != edits.keys() or any(
        set(row) != {"primary"} for row in edits.values()
    ):
        raise ValueError("Each test trip needs a single frozen reference.")
    ids = {k: [r.image_id for r in photos] for k, photos in trips.items()}
    picks = {k: editor.reference(ids[k], row["primary"]) for k, row in edits.items()}
    scores = {
        label: expansion.evaluate(ids, rows, edits)["primary"]
        for label, rows in ranked.items()
    }
    if report:
        return contender_audit.curves(root, trips, ranked, edits)
    if gallery:
        repeats = repeat_edits(visual=True)
        previews = [
            album(
                f"Trip {int(key[1:])}",
                photos,
                picks[key],
                {label: rows[key] for label, rows in ranked.items()},
                repeats={
                    label: editor.reference(ids[key], cells[:10])
                    for label, cells in repeats[key].items()
                },
                preview_size=460,
            )
            for key, photos in trips.items()
        ]
        write_gallery(
            gallery,
            previews,
            "The assistant chose ten photos per trip before ranking. Compare the "
            "experimental SigLIP + Qwen editor with version 0.6.2 and Apple Vision. "
            "Each trip needs nine exact matches in the first 30. Switch editors "
            "to see the two independent repeats.",
            replay=True,
        )
    passed = contender_audit.decision(scores, baseline=BASELINE, candidate=CANDIDATE)
    return {
        "passed_release_checks": passed,
        "met_recall_goal": scores[CANDIDATE]["total"]["passed"] == len(trips),
        "scores": scores,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--curves", action="store_true")
    mode.add_argument("--export-picks", action="store_true")
    mode.add_argument("--download-from", type=Path)
    mode.add_argument("--gallery", type=Path)
    args = parser.parse_args()
    if args.export_picks:
        expansion_albums.copy_picks(
            EXPANSION, manifest(), answers(), EXPANSION / "visual-keepers"
        )
    elif args.verify or args.download_from:
        expansion_albums.prepare_albums(EXPANSION, manifest(), args.download_from)
    elif args.curves:
        print(serialize(run(report=True)))
    else:
        print(json.dumps(run(gallery=args.gallery), indent=2))
