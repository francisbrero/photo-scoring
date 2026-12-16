"""Prepare the owner-rated REAL-CUR research benchmark outside the app library."""

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from photo_score.ingestion.discover import compute_image_id, discover_images
from photo_score.storage.models import ImageRecord

URL = (
    "https://drive.usercontent.google.com/download?"
    "id=18hL9NGHGUqBM6mKXlJ2fX2QrHGhd1gWa&export=download&confirm=t"
)
ARCHIVE_SIZE = 39_419_857
ARCHIVE_SHA = "2b26ae8f2170fc237049a6897802d1c51aea140d113e2f4ede9fafc62d56c5ea"
INPUTS_SHA = "122026d665398f016d2a701b9f6c1a9b168a09a257e59dc75b1e70dd3e4244d3"
RATINGS_SHA = "581dde3254c9c65676504e1b95684774fdb453ebdc9e7c8889298a5ebdc41be4"

# Keep each owner intact and place visually overlapping albums on one side.
SPLITS = {"dev": (1, 3, 5, 6, 7, 9, 13), "holdout": (2, 4, 8, 10, 11, 12, 14)}
SPLIT_OF = {
    f"album_{number:02d}": split
    for split, numbers in SPLITS.items()
    for number in numbers
}


def albums(split: str) -> tuple[str, ...]:
    return tuple(f"album_{number:02d}" for number in SPLITS[split])


def _verified(data: bytes, digest: str, name: str) -> bytes:
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{name} differs from the frozen REAL-CUR benchmark.")
    return data


def _write(path: Path, data: bytes) -> None:
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"{path.name} already exists with different content.")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(data)


def _unpack(archive: ZipFile, root: Path) -> None:
    # Never extract original paths. The source subfolders encode the rating.
    entries = defaultdict(list)
    for info in archive.infolist():
        match = re.fullmatch(
            r"Album_(\d+)/([1-5])/[^/]+\.(jpg|png)", info.filename, re.IGNORECASE
        )
        if match:
            digest = hashlib.sha256(archive.read(info)).hexdigest()
            entries[digest].append((f"album_{int(match[1]):02d}", int(match[2]), info))

    labels = defaultdict(dict)
    paths = {}
    for digest, copies in entries.items():
        # All 14 repeated hashes in this archive have conflicting ratings.
        if len(copies) != 1:
            continue
        album, score, info = copies[0]
        labels[album][digest] = score
        suffix = Path(info.filename).suffix.lower()
        paths[f"{SPLIT_OF[album]}/{album}/{digest}{suffix}"] = info

    names = ("\n".join(sorted(paths)) + "\n").encode()
    scores = (json.dumps(labels, indent=2, sort_keys=True) + "\n").encode()
    _write(root / "inputs.txt", _verified(names, INPUTS_SHA, "Image list"))
    _write(root / "ratings.json", _verified(scores, RATINGS_SHA, "Owner ratings"))
    for name in sorted(paths):
        _write(root / name, archive.read(paths[name]))


def prepare(root: Path) -> None:
    path = root / "realcur.zip"
    if not path.exists():
        with urlopen(URL, timeout=180) as response:
            data = response.read(ARCHIVE_SIZE + 1)
        _write(path, _verified(data, ARCHIVE_SHA, path.name))
    elif compute_image_id(path) != ARCHIVE_SHA:
        raise ValueError("Unexpected realcur.zip. Choose a clean data directory.")
    with ZipFile(path) as archive:
        _unpack(archive, root)
    for album in SPLIT_OF:
        records(root, album)


def records(root: Path, album: str) -> list[ImageRecord]:
    """Return one verified album in content-hash order without reading ratings."""
    prefix = f"{SPLIT_OF[album]}/{album}/"
    manifest = _verified((root / "inputs.txt").read_bytes(), INPUTS_SHA, "Image list")
    expected = [n for n in manifest.decode().splitlines() if n.startswith(prefix)]
    photos = discover_images(root / prefix)
    if [prefix + p.relative_path for p in photos] != expected or any(
        p.image_id != Path(p.filename).stem for p in photos
    ):
        raise ValueError(f"Missing, modified or extra images in {album}.")
    return photos


def references(root: Path, album: str) -> dict[str, int]:
    """The album owner's 1–5 ratings keyed by source content hash."""
    data = _verified((root / "ratings.json").read_bytes(), RATINGS_SHA, "Owner ratings")
    return json.loads(data)[album]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    prepare(parser.parse_args().directory)
    print("Verified 2,842 unique REAL-CUR photos in 14 albums for research use.")
