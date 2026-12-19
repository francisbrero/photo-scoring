"""Install or verify the development trips or the separate travel audit."""

import argparse
import csv
import hashlib
import json
import re
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZipFile

import httpx

from .albums import BLIND, _install, verify
from .assets import fetch

ROOT = Path("build/recall-lab/editor")
INDEX = "https://hucvl.github.io/visual-storygraphs/yfcmmf00m-cities.zip"
INDEX_SHA = "5b92cd21758c70d33a2c323f5eb334439059ce312cc80299ceada2442a39af64"
LICENSES = {
    "Attribution License": "CC BY",
    "Attribution-ShareAlike License": "CC BY-SA",
}


def development() -> dict[str, dict]:
    return json.loads(Path(__file__).with_name("editor-development.json").read_text())


def audit_trips() -> dict[str, dict]:
    return json.loads(Path(__file__).with_name("editor-audit.json").read_text())


def links(archive: ZipFile, trip: dict) -> list[str]:
    """Recover the exact positions in the pinned archive, even if links expire."""
    paths = {}
    for source in trip["sources"]:
        raw = archive.read(source + ".csv").decode("utf8", "replace")
        rows = csv.DictReader(StringIO(raw), delimiter="\t", quoting=csv.QUOTE_NONE)
        for row in rows:
            if row["video_b"] != "False" or row["license_s"] not in LICENSES:
                continue
            match = re.fullmatch(
                r"http://farm\d+\.staticflickr\.com/(\d+/\d+_[0-9a-f]{10}\.jpg)",
                row["url_s"],
            )
            if match:
                paths[match[1]] = row
    ordered = sorted(paths, key=lambda p: hashlib.sha256(p.encode()).digest())
    skip = set(trip.get("skip", []))
    chosen = [p for i, p in enumerate(ordered) if i not in skip][:100]
    if len(chosen) != 100 or any(
        not paths[p]["urlpage_s"]
        .replace("http://", "https://")
        .startswith(trip["credit"])
        or LICENSES[paths[p]["license_s"]] != trip["license"]
        for p in chosen
    ):
        raise ValueError(f"Unexpected travel sources for {trip['sources']}.")
    return ["https://live.staticflickr.com/" + p for p in chosen]


def folders(root: Path = ROOT, *, audit: bool = False) -> dict[str, tuple[Path, str]]:
    result = {}
    if not audit:
        folder, digest = BLIND["Amsterdam"]
        result["ams"] = (Path("calibration_photos") / folder, digest)
    trips = audit_trips() if audit else development()
    for name, trip in trips.items():
        result[name] = (root / "albums" / name, trip["collection"])
    return result


def prepare(root: Path, *, download: bool = False, audit: bool = False) -> None:
    """Only explicit downloads use the network. Never open an answer key."""
    trips = audit_trips() if audit else development()
    targets = folders(root, audit=audit)
    missing = {
        key: path
        for key, (path, _) in targets.items()
        if key in trips and not path.exists() and not path.is_symlink()
    }
    for key, (path, digest) in targets.items():
        if not download or key not in missing:
            verify(path, digest)
    if download and missing:
        root.mkdir(exist_ok=True, parents=True, mode=0o700)
        with httpx.Client(timeout=60, follow_redirects=True) as client:
            data = fetch(
                client, root / "cities.zip", INDEX, INDEX_SHA, 13_634_328, offline=False
            )
        with ZipFile(BytesIO(data)) as archive:
            for name, path in missing.items():
                _install(path, links(archive, trips[name]), targets[name][1])
    split = "audit" if audit else "development"
    print(f"Verified {len(targets)} complete {split} trips.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download", action="store_true", help="Install missing extra trips."
    )
    parser.add_argument(
        "--audit", action="store_true", help="Use the six new test contributors."
    )
    args = parser.parse_args()
    prepare(ROOT, download=args.download, audit=args.audit)
