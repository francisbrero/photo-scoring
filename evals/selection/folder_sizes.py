"""Evaluate different folder sizes from the same public training contributors."""

import argparse
import hashlib
import json
import os
import re
import shutil
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from photo_score.triage import blind

from . import expansion_albums, scale, seasons, supplement
from .albums import verify

ROOT = expansion_albums.EXPANSION.parent / "sizes"
FOLDERS = {16: "small", 168: "large"}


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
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
    print(f"{len(rows)} trips at each of 16, 100 and 168 photos.")
    if args.verify or args.download_from or args.build_small or args.sheets:
        prepare(
            rows,
            metadata=args.download_from,
            build_small=args.build_small or args.download_from is not None,
            sheets=args.sheets,
        )
