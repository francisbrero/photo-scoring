"""Install or verify the blind travel albums without reading any selections."""

import argparse
import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from photo_score.ingestion.discover import discover_images
from photo_score.triage.reference import collection_digest

INDEX = "https://hucvl.github.io/visual-storygraphs/summary-set.zip"
INDEX_SHA = "0b655587a113c8901beff8e1ee0392eb05a9d58f9e6ba75045e69ab924805771"
BLIND = {
    "Amsterdam": (
        "01-Amsterdam",
        "266fb8526e073d1d52af42ecc8220146b014ecda272be2c0372e6c1e37a818ff",
    ),
    "Istanbul": (
        "02-Istanbul",
        "e280fe0c5005f88af928f8a7859030b0c860b6e06a88ce54441f0e7121d200e8",
    ),
    "New York": (
        "03-New-York",
        "98a593ce3cd0431e5525172a9052536b93688dfb3d227ce7b90eaceef7b92ece",
    ),
}
PUBLIC = {
    "Tokyo": (
        "Tokyo",
        "991f63a9754314d3a528da1bfeb6ffdaad73955b63e610d0c35aaa9c73dff179",
    ),
    "Venice": (
        "Venice",
        "5ff3d85141c22fc3e2b681f60436b11d5244cd21ec698b5800e3cf4b0b2f2132",
    ),
}


def _download(url: str) -> bytes:
    with urlopen(url, timeout=30) as response:
        data = response.read(6_000_001)
    if len(data) > 6_000_000:
        raise ValueError("Unexpected download size.")
    return data


def _links(index: bytes, city: str) -> list[str]:
    if hashlib.sha256(index).hexdigest() != INDEX_SHA:
        raise ValueError("The travel album index changed.")
    # Only use the photo list. Never open the human summaries or extract paths.
    with ZipFile(BytesIO(index)) as archive:
        rows = json.loads(archive.read(city + ".json"))
    links = []
    for row in rows:
        suffix = "/".join(row["url"].split("/")[-2:])
        if not re.fullmatch(r"[0-9]+/[0-9]+_[0-9a-f]{10}_b\.jpg", suffix):
            raise ValueError(f"Unexpected photo URL in {city}.")
        links.append("https://live.staticflickr.com/" + suffix)
    if len(links) != 100 or len(set(links)) != 100:
        raise ValueError(f"Expected 100 distinct photo URLs for {city}.")
    return links


def verify(folder: Path, digest: str, *, size: int = 100) -> None:
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"Expected a local album at {folder}.")
    photos = discover_images(folder, strict=True)
    ids = [p.image_id for p in photos]
    if (
        len(photos) != size
        or ids != sorted(set(ids))
        or collection_digest(ids) != digest
        or any(
            p.file_path.is_symlink() or p.relative_path != f"{i:03}.jpg"
            for i, p in enumerate(photos, 1)
        )
    ):
        raise ValueError(f"Missing, extra, renamed or altered photos in {folder}.")


def _install(folder: Path, links: list[str], digest: str, *, size: int = 100) -> None:
    # Publish only a complete album. Never merge with an existing collection.
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as stage:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for data in pool.map(_download, links):
                name = hashlib.sha256(data).hexdigest()
                with (Path(stage) / name).open("xb") as file:
                    file.write(data)
        for i, path in enumerate(sorted(Path(stage).iterdir()), 1):
            photo = path.rename(Path(stage) / f"{i:03}.jpg")
            photo.chmod(0o600)
            # Download order and timestamps must not suggest a sequence.
            os.utime(photo, (946684800, 946684800))
        verify(Path(stage), digest, size=size)
        if folder.is_symlink() or folder.exists():
            raise FileExistsError(folder)
        Path(stage).rename(folder)


def prepare(root: Path, *, public: bool = False, verify_only: bool = False) -> None:
    index = None
    albums = PUBLIC if public else BLIND
    for city, (name, digest) in albums.items():
        folder = root / name
        if verify_only or folder.exists() or folder.is_symlink():
            verify(folder, digest)
        else:
            if index is None:
                index = _download(INDEX)
            _install(folder, _links(index, city), digest)
        print(f"Verified 100 distinct photos in {folder}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--public", action="store_true", help="Use Tokyo and Venice only."
    )
    parser.add_argument(
        "--verify-only", action="store_true", help="Never download or write."
    )
    args = parser.parse_args()
    base = Path("build/recall-lab/public" if args.public else "calibration_photos")
    try:
        prepare(base, public=args.public, verify_only=args.verify_only)
    except (OSError, ValueError) as error:
        parser.error(str(error))
