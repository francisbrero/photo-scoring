"""Reproduce the nine public Eric Kim case series without contacting a model."""

import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import httpx

INDEX = Path(__file__).with_name("manifest.json")
MANIFEST_SHA256 = "9ca998f92a58ce517283742c8de86d6b252b5d100e467df0c032cdaa6d95f544"
COLLECTION = "034658da30841500abfe29d18a1af57d97d8ee5d68a52a1759bc37cf534a71f1"
MAX_SIZE = 8_000_000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strip_metadata(source: bytes) -> bytes:
    """Drop application and comment segments before scan data, without recompression."""
    # Six published Texas JPEGs have a 28-byte trailer after EOI.
    eoi = source.rfind(b"\xff\xd9")
    if len(source) - eoi - 2 == 28:
        source = source[: eoi + 2]
    if not source.startswith(b"\xff\xd8") or not source.endswith(b"\xff\xd9"):
        raise ValueError("Invalid JPEG")
    out = bytearray(source[:2])
    start = 2
    while start + 4 <= len(source):
        if source[start] != 255:
            raise ValueError("Invalid JPEG segment")
        marker = source[start + 1]
        if marker == 0xDA:
            out.extend(source[start:])
            return bytes(out)
        size = int.from_bytes(source[start + 2 : start + 4], "big")
        end = start + 2 + size
        if size < 2 or end > len(source):
            raise ValueError("Invalid JPEG segment size")
        if not (0xE0 <= marker <= 0xEF or marker == 0xFE):
            out.extend(source[start:end])
        start = end
    raise ValueError("No JPEG scan")


def manifest() -> dict:
    data = INDEX.read_bytes().replace(b"\r\n", b"\n")
    if digest(data) != MANIFEST_SHA256:
        raise ValueError("The frozen manifest has changed")
    return json.loads(data)


def original(
    client: httpx.Client, frame: dict, directory: Path, offline: bool
) -> bytes:
    path = directory / (frame["sha256"] + ".jpg")
    if path.exists():
        data = path.read_bytes()
    else:
        if offline:
            raise FileNotFoundError(path)
        url = urlparse(frame["url"])
        if (
            url.scheme != "https"
            or url.netloc != "erickimphotography.com"
            or not url.path.startswith("/blog/wp-content/uploads/")
            or not url.path.endswith(".jpg")
            or url.query
            or url.fragment
        ):
            raise ValueError("Unexpected image URL")
        with client.stream("GET", url.geturl()) as response:
            response.raise_for_status()
            if response.headers.get("content-type", "").split(";")[0] != "image/jpeg":
                raise ValueError("Unexpected content type")
            chunks = bytearray()
            for chunk in response.iter_raw(65536):
                chunks.extend(chunk)
                if len(chunks) > min(MAX_SIZE, frame["bytes"]):
                    raise ValueError("Image exceeds expected size")
            data = bytes(chunks)
    if len(data) != frame["bytes"] or digest(data) != frame["sha256"]:
        raise ValueError(f"Original changed at {frame['url']}")
    if not path.exists():
        with path.open("xb") as file:
            file.write(data)
    return data


def prepare(root: Path, offline: bool = False) -> None:
    config = manifest()
    frames = [frame for scene in config["scenes"] for frame in scene["candidates"]]
    chosen = {
        scene["candidates"][index - 1]["id"]
        for scene in config["scenes"]
        for index in scene["marked"]
    }
    ids = {frame["id"] for frame in frames}
    if len(ids) != len(frames) or len(ids) != 86 or len(chosen) != 10:
        raise ValueError("Incomplete or duplicate frames")
    raw, opaque, keepers = (root / name for name in ("raw", "opaque", "keepers"))
    for directory in (raw, opaque, keepers):
        if directory.is_symlink():
            raise ValueError(f"Use a new private directory instead of {directory}")
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for directory, expected in ((opaque, ids), (keepers, chosen)):
        allowed = {key + ".jpg" for key in expected}
        if any(f.name not in allowed or f.is_symlink() for f in directory.iterdir()):
            raise ValueError(f"Unexpected file in {directory}")
    with httpx.Client(
        headers={
            "Accept-Encoding": "identity",
            "User-Agent": "PhotoScorerResearch/1.0",
        },
        follow_redirects=False,
        trust_env=False,
        timeout=30,
    ) as client:
        for frame in sorted(frames, key=lambda row: row["id"]):
            data = strip_metadata(original(client, frame, raw, offline))
            key = digest(data)
            if key != frame["id"]:
                raise ValueError("Opaque photo hash mismatch")
            path = opaque / (key + ".jpg")
            if path.exists():
                if digest(path.read_bytes()) != key:
                    raise ValueError(f"Modified photo at {path}")
            else:
                with path.open("xb") as file:
                    file.write(data)
                os.utime(path, (946684800, 946684800))
    # Use independent copies so filesystem link counts cannot disclose a mark.
    for key in sorted(chosen):
        path = keepers / (key + ".jpg")
        if path.exists():
            if digest(path.read_bytes()) != key:
                raise ValueError(f"Modified reference at {path}")
        else:
            with path.open("xb") as file:
                file.write((opaque / path.name).read_bytes())
    print(
        f"Verified {len(ids)} JPEGs in {opaque} and {len(chosen)} references in {keepers}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Private output outside the checkout"
    )
    parser.add_argument(
        "--offline", action="store_true", help="Require cached originals"
    )
    args = parser.parse_args()
    prepare(args.directory, args.offline)
