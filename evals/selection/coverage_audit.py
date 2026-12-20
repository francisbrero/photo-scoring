"""Evaluate the frozen scene model once on each of 15 previously unused regions."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from photo_score.storage.cache import Cache
from photo_score.triage.selection import keeper_ratings, rank_photos
from photo_score.triage.travel import sample_directory

from . import (
    contender_audit,
    editor,
    editor_albums,
    expansion,
    expansion_albums,
    opening_audit,
    repeatability,
    scale,
    supplement,
    visual_audit,
)
from .editor_gallery import album, write_gallery
from .expansion_albums import EXPANSION
from .snapshot import serialize

CANDIDATE = "Scene coverage"
BASELINE = "SigLIP + Qwen"
METHODS = {
    CANDIDATE: "apple-scenes",
    BASELINE: "apple-siglip-qwen",
    "SigLIP": "apple-siglip",
    "Apple Vision": "apple",
}


def _read(name: str) -> dict:
    file = Path(__file__).with_name(f"coverage-{name}.json")
    return json.loads(file.read_text(encoding="utf-8"))


def manifest() -> dict:
    rows = _read("trips")
    if set(rows) != {f"z{i:03}" for i in range(69, 84)}:
        raise ValueError("Expected the 15 trips from z069 to z083.")
    previous = (
        opening_audit.manifest()
        | expansion_albums.manifest(reserve=True)
        | contender_audit.manifest()
        | visual_audit.manifest()
        | editor_albums.development()
        | editor_albums.audit_trips()
        | expansion_albums.manifest()
        | supplement.manifest()
        | scale.manifest()
    )
    scale.validate_sources(rows, previous)
    regions = {row["region"] for row in rows.values()}
    if (
        len(regions) != len(rows)
        or regions.intersection(r["region"] for r in previous.values() if "region" in r)
        or any(int(r[:8], 16) % 5 for r in regions)
    ):
        raise ValueError("Expected one trip from each new reserve region.")
    return dict(sorted(rows.items()))


def references(keys: set[str]) -> tuple[dict, dict]:
    """Keep the repeat editors' twenty additional choices available for replays."""
    primary, others = _read("edits"), _read("repeats")
    if primary.keys() != keys or others.keys() != keys:
        raise ValueError("Missing or unexpected trips.")
    for key, row in primary.items():
        if set(row) != {"primary"} or set(others[key]) != {"same", "shuffled"}:
            raise ValueError("Expected the primary, same and shuffled edits.")
        repeatability._check(row["primary"], 10)
        for numbers in others[key].values():
            repeatability._check(numbers, 30)
    return primary, others


def answers(keys: set[str]) -> dict:
    primary, others = references(keys)
    return {
        k: row | {name: v[:10] for name, v in others[k].items()}
        for k, row in primary.items()
    }


def orders(root: Path, trips: dict, *, progress=None) -> dict:
    """Load each model once and keep every comparison inside a single trip."""
    photos = [
        p.model_copy(update={"relative_path": f"{key}/{p.filename}"})
        for key, group in trips.items()
        for p in group
    ]
    cache = Cache(root / "eval.db")
    ranked = {}
    for method, mode in METHODS.items():
        ratings, _ = keeper_ratings(
            photos,
            cache,
            mode=mode,
            per_folder=True,
            progress=progress,
        )
        ranked[method] = {
            k: [p.image_id for p in rank_photos(group, ratings, cache).ordered]
            for k, group in trips.items()
        }
    return ranked


def compare(ids: dict, ranked: dict, edits: dict) -> dict:
    """Preserve the original denominators, even for an incomplete run."""
    if (
        not ids
        or ranked.keys() != METHODS.keys()
        or any(rows.keys() != ids.keys() for rows in ranked.values())
    ):
        raise ValueError("Expected the same trips from every method.")
    if any(len(frames) != 100 or len(set(frames)) != 100 for frames in ids.values()):
        raise ValueError("Each trip needs 100 distinct frames.")
    scores = {
        label: expansion.evaluate(ids, rows, edits) for label, rows in ranked.items()
    }
    a, b = [scores[k]["primary"]["total"] for k in (BASELINE, CANDIDATE)]
    protected = all(ranked[BASELINE][k][:15] == ranked[CANDIDATE][k][:15] for k in ids)
    offer = (
        protected
        and not a["unscored"]
        and not b["unscored"]
        and b["hits"] > a["hits"]
        and b["passed"] >= a["passed"]
    )
    return {
        "opening_unchanged": protected,
        "passed_selection_checks": offer,
        "met_recall_goal": b["passed"] == len(ids),
        "scores": scores,
    }


def changes(scores: dict) -> dict:
    """Resample whole trips together, never individual photos or votes."""
    import numpy as np

    before = scores[BASELINE]["primary"]["trips"]
    after = scores[CANDIDATE]["primary"]["trips"]
    delta = np.array([after[k]["hits"] - before[k]["hits"] for k in sorted(before)])
    sample = np.random.default_rng(20261220).integers(
        len(delta), size=(20_000, len(delta))
    )
    means = delta[sample].mean(axis=1) * 10
    return {
        "percentage_points": round(float(delta.mean()) * 10, 2),
        "interval_95": np.percentile(means, [2.5, 97.5]).round(2).tolist(),
        "better": int((delta > 0).sum()),
        "same": int((delta == 0).sum()),
        "worse": int((delta < 0).sum()),
    }


def agreement(trips: dict, edits: dict) -> dict:
    """Report the repeat editors separately from the fixed primary result."""
    repeats = _read("repeats")
    rows = [
        repeatability.compare(edits[k]["primary"], repeats[k], row["ranks"])
        for k, row in trips.items()
    ]
    return {
        label: {
            metric: sum(row[label][metric] for row in rows) for metric in rows[0][label]
        }
        for label in rows[0]
    }


def report(ids: dict, ranked: dict, edits: dict) -> dict:
    result = compare(ids, ranked, edits)
    result["changes"] = changes(result["scores"])
    for method in (BASELINE, CANDIDATE):
        primary = result["scores"][method]["primary"]
        if not primary["total"]["unscored"]:
            primary["agreement"] = agreement(primary["trips"], edits)
    return result


def decode(indices: dict, keys: set[str]) -> tuple[dict, dict]:
    """Recover complete orders from one-based positions in file digest order."""
    if indices.keys() != keys:
        raise ValueError("Missing or unexpected saved trips.")
    ids = {k: [f"{k}/{i:03}" for i in range(1, 101)] for k in indices}
    ranked = {name: {} for name in METHODS}
    for key, row in indices.items():
        if row.keys() != METHODS.keys():
            raise ValueError("Expected the four frozen methods.")
        for name, cells in row.items():
            repeatability._check(cells, 100)
            ranked[name][key] = [ids[key][i - 1] for i in cells]
    return ids, ranked


def frozen() -> dict:
    """Recalculate all ungrouped scores from public indices without images."""
    trips = manifest()
    ids, ranked = decode(_read("orders"), set(trips))
    return report(ids, ranked, answers(set(trips)))


def install_sample(root: Path = EXPANSION) -> Path:
    """Install verified photographs and three independent references without scoring."""
    from .replay_folders import copy_album, save_openings

    output = sample_directory()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Travel sample already exists at {output}.")
    sources = manifest()
    trips = editor.load_trips(expansion_albums.folders(root, sources))
    edits = answers(set(trips))
    credits = [
        "Photo Scorer travel test",
        "Unaltered photo files with new filenames. Each edit holds copies of its ten picks.",
        "The credits below cover all four folders. License names follow YFCC14M metadata.",
        "https://huggingface.co/datasets/ARKseal/YFCC14M_subset_webdataset",
        "",
    ]
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as stage:
        batch = Path(stage) / "sample"
        batch.mkdir(mode=0o700)
        answers_by_trip = []
        for key, photos in trips.items():
            label = f"Trip-{int(key[1:]):02}"
            answers_by_trip.append(copy_album(batch, label, photos, edits[key]))
            row = sources[key]
            credits.append(f"{label}  {row['credit']}  {row['license']}")
        save_openings(
            batch, [p for trip in trips.values() for p in trip], answers_by_trip
        )
        (batch / "CREDITS.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")
        batch.rename(output)
    return output


def run(
    root: Path = EXPANSION,
    gallery: Path | None = None,
    *,
    curves: bool = False,
    replay: Path | None = None,
) -> dict:
    trips = editor.load_trips(expansion_albums.folders(root, manifest()))
    edits = answers(set(trips))
    ranked = orders(root, trips)
    ids = {k: [r.image_id for r in photos] for k, photos in trips.items()}
    result = report(ids, ranked, edits)
    if curves or replay or gallery:
        if any(s["primary"]["total"]["unscored"] for s in result["scores"].values()):
            raise ValueError(
                "Rerun the comparison without export to see incomplete results."
            )
    if curves:
        return contender_audit.curves(root, trips, ranked, edits)
    if replay:
        from . import replay_folders

        replay_folders.write(
            replay,
            {"trips_69_to_83": list(trips)},
            trips,
            _read("edits"),
            _read("repeats"),
            ranked,
            methods=METHODS,
        )
    if gallery:
        previews = [
            album(
                f"Trip {int(key[1:])}",
                photos,
                editor.reference(ids[key], edits[key]["primary"]),
                {label: rows[key] for label, rows in ranked.items()},
                repeats={
                    name: editor.reference(ids[key], edits[key][name])
                    for name in ("same", "shuffled")
                },
                preview_size=460,
            )
            for key, photos in trips.items()
        ]
        write_gallery(
            gallery,
            previews,
            "The goal is nine exact matches in 30 reviews on each trip. "
            "Compare Scene coverage with SigLIP + Qwen from position 16. "
            "Switch between the three independent edits to see where they agree.",
            replay=True,
        )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--frozen", action="store_true", help="Score the saved rankings without photos."
    )
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--curves", action="store_true")
    mode.add_argument("--download-from", type=Path)
    mode.add_argument("--gallery", type=Path)
    mode.add_argument("--replay-folders", type=Path)
    mode.add_argument(
        "--install-sample",
        action="store_true",
        help="Install the 15 verified trips and three edits in the local app profile.",
    )
    args = parser.parse_args()
    if args.frozen:
        print(json.dumps(frozen(), indent=2))
    elif args.install_sample:
        print(install_sample())
    elif args.verify or args.download_from:
        expansion_albums.prepare_albums(EXPANSION, manifest(), args.download_from)
    elif args.curves:
        print(serialize(run(curves=True)))
    else:
        print(
            json.dumps(run(gallery=args.gallery, replay=args.replay_folders), indent=2)
        )
