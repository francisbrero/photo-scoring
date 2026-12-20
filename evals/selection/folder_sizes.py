"""Evaluate different folder sizes from the same public training contributors."""

import argparse
import hashlib
import json
import os
import re
import shutil
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from photo_score.ingestion.discover import discover_images
from photo_score.triage import blind
from photo_score.triage.keepers import evaluate_keepers

from . import expansion_albums, scale, seasons, supplement
from .albums import verify

ROOT = expansion_albums.EXPANSION.parent / "sizes"
FOLDERS = {16: "small", 168: "large"}
SIZES = (16, 100, 168)
MODES = ("apple", "apple-siglip-qwen", "apple-scenes")
EDITORS = ("primary", "repeat")


def sample(key: str) -> list[int]:
    """Get zero-based positions in the original 100, returned in digest order."""

    def priority(j: int) -> bytes:
        return hashlib.sha256(f"folder-size-v1/{key}/{j}".encode()).digest()

    return sorted(sorted(range(100), key=priority)[:16])


def validate(rows: dict[str, dict]) -> None:
    originals = scale.manifest()
    if not rows or not rows.keys() <= originals.keys():
        raise ValueError("Expected existing 90-day training trips.")
    selected = {k: originals[k] for k in rows}
    folds = Counter(supplement.folds(selected).values())
    regions = {r["region"] for r in selected.values()}
    if max(folds.values()) > 6 or len(regions) != len(rows):
        raise ValueError("At most six trips per fold and one per region.")
    previous = seasons.previous() | seasons.training()[0]
    used = {i for row in previous.values() for i in row.get("rows", ())}
    digests = {row["collection"] for row in previous.values()}
    for key, row in rows.items():
        new = row["rows"]
        if (
            len(new) != 68
            or any(type(i) is not int or not 0 <= i < 14_825_233 for i in new)
            or new != sorted(set(new))
            or not used.isdisjoint(new)
        ):
            raise ValueError(f"Expected 68 unused source rows for {key}.")
        used.update(new)
        for field in ("small", "collection"):
            digest = row[field]
            if not re.fullmatch(r"[a-f0-9]{64}", digest) or digest in digests:
                raise ValueError(f"Invalid or repeated collection digest for {key}.")
            digests.add(digest)


def manifest() -> dict[str, dict]:
    source = Path(__file__).with_name("size-sample.json")
    rows = json.loads(source.read_text(encoding="utf-8"))
    validate(rows)
    return dict(sorted(rows.items()))


def folders(size: int, root: Path = ROOT) -> Path:
    if size == 100:
        return expansion_albums.EXPANSION / "albums"
    return root / FOLDERS[size] / "albums"


def _small(key: str, original: Path, folder: Path, digest: str) -> None:
    """Copy the fixed subset into a new folder only after checking its identity."""
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as stage:
        for i, j in enumerate(sample(key), 1):
            target = Path(stage) / f"{i:03}.jpg"
            shutil.copyfile(original / f"{j + 1:03}.jpg", target)
            target.chmod(0o600)
            os.utime(target, (946684800, 946684800))
        verify(Path(stage), digest, size=16)
        if folder.is_symlink() or folder.exists():
            raise FileExistsError(folder)
        Path(stage).rename(folder)


def prepare(
    rows: dict[str, dict],
    *,
    metadata: Path | None = None,
    build_small: bool = False,
    sheets: Path | None = None,
) -> None:
    old = scale.manifest()
    trips = {k: old[k] for k in rows}
    larger = {
        k: {
            **trips[k],
            "collection": row["collection"],
            "rows": sorted(trips[k]["rows"] + row["rows"]),
        }
        for k, row in rows.items()
    }
    expansion_albums.prepare_albums(expansion_albums.EXPANSION, trips, metadata)
    expansion_albums.prepare_albums(ROOT / "large", larger, metadata, size=168)
    for k, row in rows.items():
        small = folders(16) / k
        if build_small and not small.exists() and not small.is_symlink():
            _small(k, folders(100) / k, small, row["small"])
        verify(small, row["small"], size=16)
    print(f"Verified {len(rows)} subsets of 16 photos.")
    if sheets is None:
        return
    sheets.mkdir(mode=0o700, parents=True)
    for size, name in FOLDERS.items():
        for key in rows:
            for label, shuffled in (("primary", False), ("repeat", True)):
                blind.prepare(
                    folders(size) / key,
                    sheets / name / label / key,
                    shuffle=shuffled,
                    expected_count=size,
                )


def edits(keys: set[str]) -> dict:
    file = Path(__file__).with_name("size-edits.json")
    choices = json.loads(file.read_text(encoding="utf-8"))
    originals = scale.training()[1]
    if choices.keys() != keys:
        raise ValueError("Missing or unexpected trips in the new edits.")
    for key, row in choices.items():
        if set(row) != {"16", "168"}:
            raise ValueError("Expected new edits at 16 and 168.")
        row["100"] = {name: v[:10] for name, v in originals[key].items()}
        if any(set(group) != set(EDITORS) for group in row.values()):
            raise ValueError("Expected both a first and a shuffled edit.")
    return choices


def measure(size: int, picks: list[int], order: list[int]) -> dict:
    """Use exactly the same per-folder limits as Check my picks."""
    if (
        size not in SIZES
        or not isinstance(picks, list)
        or len(picks) != (size + 5) // 10
        or not isinstance(order, list)
        or any(type(i) is not int for i in picks + order)
    ):
        raise ValueError("Invalid folder size, reference count or position.")
    report = evaluate_keepers(
        [str(i + 1) for i in range(size)],
        list(map(str, picks)),
        list(map(str, order)),
    )
    opening = max(1, size // 20)
    return {
        "opening_hits": len(set(picks[:opening]).intersection(order[:opening])),
        "same_size_hits": len(set(picks).intersection(order[: len(picks)])),
        "hits": report.hits,
        "reviewed": report.reviewed,
        "unscored": report.unscored,
        "passed": report.passed,
        "required_rank": report.min_review_for_90,
        "pick_ranks": list(report.keeper_ranks.values()),
    }


def agreement(choices: dict) -> dict:
    """Compare equal-size choices before opening any rankings."""
    counts = {}
    for size in SIZES:
        rows = [trip[str(size)] for trip in choices.values()]
        shared = [measure(size, r["primary"], r["repeat"]) for r in rows]
        counts[str(size)] = {
            "opening": sum(row["opening_hits"] for row in shared),
            "full": sum(row["same_size_hits"] for row in shared),
            "at_least_90": sum(row["passed"] for row in shared),
        }
    return counts


def compare(choices: dict, orders: dict, *, details: bool = False) -> dict:
    """Count each exact vote in its own folder, even when a photo is unscored."""
    if not choices or choices.keys() != orders.keys():
        raise ValueError("Expected one ranking per trip, method and size.")
    for row in orders.values():
        if set(row) != set(map(str, SIZES)) or any(
            set(methods) != set(MODES) for methods in row.values()
        ):
            raise ValueError("Missing or unexpected sizes or methods.")
        for size in SIZES:
            methods = row[str(size)]
            end = 15 * size // 100
            if methods["apple-scenes"][:end] != methods["apple-siglip-qwen"][:end]:
                raise ValueError("Scene coverage changed the protected opening.")

    summary = {}
    for size in SIZES:
        n = str(size)
        summary[n] = {}
        for mode in MODES:
            summary[n][mode] = {}
            for editor in EDITORS:
                trips = {
                    k: measure(size, row[n][editor], orders[k][n][mode])
                    for k, row in choices.items()
                }
                totals = {
                    metric: sum(row[metric] for row in trips.values())
                    for metric in (
                        "opening_hits",
                        "same_size_hits",
                        "hits",
                        "reviewed",
                        "unscored",
                        "passed",
                    )
                }
                totals["opening_count"] = len(trips) * max(1, size // 20)
                totals["pick_count"] = len(trips) * ((size + 5) // 10)
                ranks = [t["required_rank"] for t in trips.values()]
                totals["median_required_rank"] = (
                    None if None in ranks else median(ranks)
                )
                totals["all_pass_at"] = None if None in ranks else max(ranks)
                if details:
                    totals["trips"] = trips
                summary[n][mode][editor] = totals
    return summary


def rankings() -> dict:
    file = Path(__file__).with_name("size-orders.json")
    return json.loads(file.read_text(encoding="utf-8"))


def replay(*, details: bool = False) -> dict:
    return compare(edits(set(manifest())), rankings(), details=details)


def gallery(dest: Path) -> None:
    """Reuse previews across sizes, mapping each local position to the same image."""
    from . import editor_gallery

    if dest.exists() or dest.is_symlink() or dest.suffix.lower() != ".html":
        raise ValueError("Choose a new HTML file for the gallery.")
    rows = manifest()
    choices, orders = edits(set(rows)), rankings()
    report = compare(choices, orders, details=True)
    prepare(rows)
    labels = {
        "apple-scenes": "Scene coverage",
        "apple-siglip-qwen": "SigLIP + Qwen",
        "apple": "Apple Vision",
    }
    trips = report["168"]["apple-scenes"]["primary"]["trips"]
    albums = []
    for key in sorted(trips, key=lambda k: (trips[k]["hits"], k)):
        photos = discover_images(folders(168) / key, strict=True)
        index = {p.image_id: i for i, p in enumerate(photos)}
        subsets = {}
        for size in SIZES:
            local = discover_images(folders(size) / key, strict=True)
            ids = [index[p.image_id] for p in local]
            row = choices[key][str(size)]
            panel = [[ids[p - 1] for p in row[e]] for e in EDITORS]
            ranked = {}
            for mode, name in labels.items():
                order = orders[key][str(size)][mode]
                if len(order) != size:
                    raise ValueError("A visual comparison needs complete rankings.")
                ranked[name] = [ids[p - 1] for p in order]
            subsets[str(size)] = {"picks": panel[0], "panel": panel, "orders": ranked}
        albums.append(
            {
                "name": key,
                "files": [p.filename for p in photos],
                "previews": [editor_gallery._preview(p, 320) for p in photos],
                "subsets": subsets,
                **subsets["168"],
            }
        )
    editor_gallery.write_gallery(
        dest,
        albums,
        "These 30 public contributors also have training albums. Each ranking excludes "
        "the contributor’s whole fold from training. Each size has its own two edits. "
        "Frame names refer to the 168-photo folder throughout.",
        replay=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gallery", type=Path, help="Create a local HTML gallery.")
    parser.add_argument("--agreement", action="store_true", help="Compare edits alone.")
    parser.add_argument(
        "--rankings", action="store_true", help="Replay the held-fold rankings."
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="Include ranks of all picks for each trip.",
    )
    parser.add_argument("--verify", action="store_true", help="Check all local albums.")
    parser.add_argument("--download-from", type=Path, metavar="METADATA")
    parser.add_argument(
        "--build-small", action="store_true", help="Copy 16 files per album."
    )
    parser.add_argument(
        "--sheets", type=Path, help="Make new blind tests in a new directory."
    )
    args = parser.parse_args()
    rows = manifest()
    if not args.rankings and not args.details and not args.agreement:
        print(f"{len(rows)} trips at each of 16, 100 and 168 photos.")
    if args.verify or args.download_from or args.build_small or args.sheets:
        prepare(
            rows,
            metadata=args.download_from,
            build_small=args.build_small or args.download_from is not None,
            sheets=args.sheets,
        )
    if args.gallery:
        gallery(args.gallery)
    if args.agreement:
        print(json.dumps(agreement(edits(set(rows))), indent=2))
    elif args.rankings or args.details:
        print(json.dumps(replay(details=args.details), indent=2))
