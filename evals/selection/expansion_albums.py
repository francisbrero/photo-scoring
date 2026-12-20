"""Verify the additional travel albums, or restore missing albums from public URLs."""

import argparse
import hashlib
import json
import math
import re
import shutil
from collections.abc import Iterator
from pathlib import Path

from .albums import _install, verify
from .editor_albums import LICENSES, ROOT

EXPANSION = ROOT / "expansion"


def manifest(*, reserve: bool = False) -> dict[str, dict]:
    source = "editor-reserve.json" if reserve else "editor-extra.json"
    return json.loads(Path(__file__).with_name(source).read_text())


def folders(root: Path, trips: dict[str, dict]) -> dict[str, tuple[Path, str]]:
    return {
        name: (root / "albums" / name, entry["collection"])
        for name, entry in trips.items()
    }


def _rows(metadata: Path, indices: set[int]) -> Iterator[tuple[int, dict]]:
    """Read only the fields needed to identify and verify the source rows."""
    import pyarrow.parquet as pq

    data = pq.ParquetFile(metadata)
    columns = ["uid", "licensename", "downloadurl", "latitude", "longitude"]
    if data.metadata.num_rows != 14_825_233:
        raise ValueError("Use the pinned YFCC14M metadata in EDITOR-EXPANSION.md.")
    remaining = sorted(indices, reverse=True)
    offset = 0
    for batch in data.iter_batches(columns=columns, use_threads=False):
        selected = []
        while remaining and remaining[-1] < offset + len(batch):
            selected.append(remaining.pop() - offset)
        if selected:
            for i, row in zip(selected, batch.take(selected).to_pylist(), strict=True):
                yield offset + i, row
        if not remaining:
            return
        offset += len(batch)


def _url(trip: dict, row: dict) -> str:
    location = (math.floor(row["latitude"] / 2), math.floor(row["longitude"] / 2))
    match = re.fullmatch(
        r"https?://farm\d+\.staticflickr\.com/(\d+/\d+_[0-9a-f]{10})(?:_[a-z])?\.jpg",
        row["downloadurl"],
    )
    if (
        not match
        or f"https://www.flickr.com/photos/{row['uid']}/" != trip["credit"]
        or LICENSES.get(row["licensename"]) != trip["license"]
        or hashlib.sha256(repr(location).encode()).hexdigest() != trip["region"]
    ):
        raise ValueError("Unexpected author, license, region or photo URL.")
    return "https://live.staticflickr.com/" + match[1] + ".jpg"


def links(
    metadata: Path, trips: dict[str, dict], *, size: int = 100
) -> dict[str, list[str]]:
    index = {i: name for name, trip in trips.items() for i in trip["rows"]}
    if any(len(t["rows"]) != size for t in trips.values()) or len(index) != size * len(
        trips
    ):
        raise ValueError(f"Each contributor must have {size} distinct source rows.")
    result: dict[str, list[str]] = {name: [] for name in trips}
    for i, row in _rows(metadata, set(index)):
        name = index[i]
        result[name].append(_url(trips[name], row))
    if any(len(set(urls)) != size for urls in result.values()):
        raise ValueError("Missing or repeated source URLs.")
    return result


def export_picks(root: Path) -> None:
    """Make exact keeper copies for Check my picks without running any model."""
    from .expansion import choices

    copy_picks(root, manifest(reserve=True), choices(reserve=True), root / "keepers")


def copy_picks(root: Path, trips: dict, edits: dict, dest: Path) -> None:
    from .editor import load_trips, reference

    albums = load_trips(folders(root, trips))
    if albums.keys() != edits.keys():
        raise ValueError("Incomplete test set.")
    dest.mkdir(mode=0o700)
    for name, photos in albums.items():
        sources = {p.image_id: p for p in photos}
        folder = dest / name
        folder.mkdir(mode=0o700)
        for key in reference(list(sources), edits[name]["primary"]):
            photo = sources[key]
            photo.require_current()
            shutil.copyfile(photo.file_path, folder / photo.filename)
            photo.require_current()
    print(f"Copied ten picks for each of {len(albums)} trips into {dest}.")


def prepare(root: Path, *, reserve: bool, download_from: Path | None) -> None:
    """Verify every existing trip before any optional downloads."""
    prepare_albums(root, manifest(reserve=reserve), download_from)


def prepare_albums(
    root: Path, trips: dict, download_from: Path | None, *, size: int = 100
) -> None:
    targets = folders(root, trips)
    missing = {}
    for key, (folder, digest) in targets.items():
        if download_from and not folder.exists() and not folder.is_symlink():
            missing[key] = trips[key]
        else:
            verify(folder, digest, size=size)
    if download_from and missing:
        for name, urls in links(download_from, missing, size=size).items():
            folder, digest = targets[name]
            _install(folder, urls, digest, size=size)
    print(f"Verified {len(trips)} complete travel albums.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reserve", action="store_true", help="Only the reserve trips."
    )
    parser.add_argument(
        "--download-from",
        type=Path,
        metavar="METADATA",
        help="Install missing albums using the pinned local Parquet file.",
    )
    parser.add_argument(
        "--export-picks",
        action="store_true",
        help="Create the reserve keeper folders for the desktop app and CLI.",
    )
    args = parser.parse_args()
    if args.export_picks and not args.reserve:
        parser.error("--export-picks requires --reserve.")
    prepare(EXPANSION, reserve=args.reserve, download_from=args.download_from)
    if args.export_picks:
        export_picks(EXPANSION)
