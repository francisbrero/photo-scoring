"""Prepare the frozen FGAesthetics still-photo bursts for local evaluation."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess

import httpx
from PIL import Image, ImageChops

REVISION = "5751fd40d5f6300b10a6d9770a52c2f83188f4ee"
BASE = f"https://huggingface.co/datasets/yzc002/FGAesthetics/resolve/{REVISION}"
INDEX = Path(__file__).with_name("ranges.json")
INDEX_HASH = "295440b13b4623e1e6513b74917656432f47d8b4d5f3dabe9a1ad165317cfca8"
LABEL_HASH = "afc66d89672321ec9697b6fcb5587a958ea0c04ca606995ff903dbcb4cdacf45"
COLLECTION_IDS = {
    "dev": "ef8e33491cc400b4fde31dab948ab3f908f404cc82818c4a96f1c50c0255ab3d",
    "test": "7b23393e6aea8304d3b3958b6ff04977f3126ce0365381ddb5d25c41c8d180f7",
}
REFERENCE_SHA256 = {
    "dev": "a9d7c0a8771bc941716887cf6a7a38a7e3fb3a8dd34b0d7155a94513f20cc847",
    "test": "c3a3ae9be7d7773e0d656c9ed0e58e1108894c3f28fb0ad46f56e0d5b7ff22c9",
}
BURST_LENGTHS = {"dev": {3: 46, 4: 13, 5: 1}, "test": {3: 117, 4: 32, 5: 3}}
# RAR5 signature and CRC-protected header for a single volume, then end marker.
BEGIN = bytes.fromhex("526172211a070100c51a333203010000")
END = bytes.fromhex("1d77565103050400")
FrameRanks = dict[int, dict[int, int]]


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def index(split: str) -> list[dict]:
    data = INDEX.read_bytes().replace(b"\r\n", b"\n")
    if digest(data) != INDEX_HASH:
        raise ValueError("Frozen range index changed")
    return json.loads(data)[split]


def store(path: Path, data: bytes) -> None:
    if path.is_symlink():
        raise ValueError(f"Unexpected link at {path}")
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Modified file at {path}")
    else:
        with path.open("xb") as file:
            file.write(data)
        os.utime(path, (946684800, 946684800))


def fetch(
    client: httpx.Client,
    path: Path,
    url: str,
    expected: str,
    length: int,
    offset: int | None = None,
    *,
    offline: bool,
) -> bytes:
    if path.is_symlink():
        raise ValueError(f"Unexpected link at {path}")
    if path.exists():
        data = path.read_bytes()
    else:
        if offline:
            raise FileNotFoundError(path)
        headers = {}
        if offset is not None:
            span = f"{offset}-{offset + length - 1}"
            headers["Range"] = "bytes=" + span
        with client.stream("GET", url, headers=headers) as response:
            response.raise_for_status()
            if offset is not None and (
                response.status_code != 206
                or not response.headers.get("content-range", "").startswith(
                    f"bytes {span}/"
                )
            ):
                raise ValueError("Server did not honor the pinned byte range")
            body = bytearray()
            for chunk in response.iter_raw(65536):
                body.extend(chunk)
                if len(body) > length:
                    raise ValueError("Oversized download")
            data = bytes(body)
    if len(data) != length or digest(data) != expected:
        raise ValueError(f"Archive hash mismatch at {path.name}")
    if not path.exists():
        store(path, data)
    return data


def unpack(data: bytes, entry: str | None = None) -> bytes:
    """Read only pinned archive bytes. No archived path is written to disk."""
    tool = shutil.which("bsdtar")
    if tool is None:
        raise RuntimeError("Install libarchive's bsdtar with RAR5 support")
    command = [tool, "-xOf", "-"]
    if entry:
        command.append(entry)
    return subprocess.run(
        command, input=data, capture_output=True, timeout=30, check=True
    ).stdout


def parse_labels(data: bytes, selected: set[int] | None = None) -> FrameRanks:
    """Validate all pair directions and one complete strict ordering per series."""
    ranks: FrameRanks = defaultdict(dict)
    seen: dict[int, set[tuple[int, int]]] = defaultdict(set)
    for line in data.decode("ascii").splitlines():
        key, a, b, prob, ra, rb = line.split()
        group, i, j, left, right = map(int, (key, a, b, ra, rb))
        if selected is not None and group not in selected:
            continue
        p = float(prob)
        if i >= j or (i, j) in seen[group]:
            raise ValueError("Invalid pair")
        seen[group].add((i, j))
        for frame, rank in ((i, left), (j, right)):
            if ranks[group].setdefault(frame, rank) != rank:
                raise ValueError("Conflicting ranks")
        if not (0 <= p <= 1) or p == 0.5 or (p > 0.5) != (left < right):
            raise ValueError("Rank direction disagrees with pair label")
    for group, values in ranks.items():
        n = len(values)
        if (
            set(values) != set(range(1, n + 1))
            or set(values.values()) != set(values)
            or len(seen[group]) != n * (n - 1) // 2
        ):
            raise ValueError("Incomplete series")
    return ranks


def clean(data: bytes) -> tuple[str, bytes]:
    """Remove ancillary data, preserving the original encoded pixel streams."""
    if data.startswith(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"):
        # These JPEGs have a single 18-byte JFIF segment and no orientation.
        result = data[:2] + data[20:]
        extension = ".jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        out = bytearray(data[:8])
        pos = 8
        while pos < len(data):
            end = pos + 12 + int.from_bytes(data[pos : pos + 4], "big")
            kind = data[pos + 4 : pos + 8]
            if end > len(data):
                raise ValueError("Truncated PNG")
            if kind in (b"IHDR", b"IDAT", b"IEND"):
                out.extend(data[pos:end])
            elif kind not in (b"sRGB", b"gAMA"):
                raise ValueError("Unexpected PNG chunk")
            pos = end
        result, extension = bytes(out), ".png"
    else:
        raise ValueError("Unexpected published image format")
    with Image.open(BytesIO(data)) as original, Image.open(BytesIO(result)) as image:
        if original.getexif().get(274, 1) != 1 or image.getexif() or image.info:
            raise ValueError("Unexpected orientation or metadata")
        if original.mode != image.mode or original.size != image.size:
            raise ValueError("Image geometry or mode changed")
        if image.mode == "RGBA" and image.getextrema()[3] != (255, 255):
            raise ValueError("Unexpected transparency")
        if any(
            band.getbbox() for band in ImageChops.difference(original, image).split()
        ):
            raise ValueError("Decoded pixels changed")
    return extension, result


def prepare(root: Path, split: str, *, offline: bool = False) -> None:
    rows = index(split)
    if root.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError(
            "Keep the research photographs and labels outside the repository"
        )
    private, opaque = root / "private", root / "opaque"
    archives, originals = private / "archives", private / "originals"
    for folder in (root, private, archives, originals, opaque):
        if folder.is_symlink():
            raise ValueError(f"Unexpected directory link at {folder}")
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    answer_key = private / "reference.json"
    if answer_key.is_symlink() or (
        answer_key.exists()
        and digest(answer_key.read_bytes()) != REFERENCE_SHA256[split]
    ):
        raise ValueError("Use a separate directory for each split")
    scenes, names, ids = [], set(), set()
    with httpx.Client(
        headers={
            "Accept-Encoding": "identity",
            "User-Agent": "PhotoScoringResearch/1.0",
        },
        trust_env=False,
        follow_redirects=True,
        timeout=40,
    ) as client:
        labels = fetch(
            client,
            archives / "label.rar",
            BASE + "/label.rar",
            LABEL_HASH,
            200224,
            offline=offline,
        )
        label_file = "natural_test.txt" if split == "test" else "natural_train.txt"
        text = unpack(labels, "label/" + label_file)
        store(private / label_file, text)
        # Test uses every eligible series. Dev is a fixed sample from train.
        selected = {row["series"] for row in rows} if split == "dev" else None
        ranks = parse_labels(text, selected)
        eligible = {
            group: frames for group, frames in ranks.items() if len(frames) >= 3
        }
        if (
            Counter(map(len, eligible.values())) != BURST_LENGTHS[split]
            or any(not 1 <= k <= 5953 for k in eligible)
            or [r["series"] for r in rows] != sorted(eligible)
        ):
            raise ValueError("Unexpected natural series or split")
        for number, row in enumerate(rows, 1):
            group = row["series"]
            key = f"{group:06}"
            chunk = fetch(
                client,
                archives / f"{key}.bin",
                f"{BASE}/natural-img.part{row['part']}.rar",
                row["sha256"],
                row["length"],
                row["offset"],
                offline=offline,
            )
            # Pinned ranges contain full consecutive RAR5 entries for one burst.
            payload = unpack(BEGIN + chunk + END)
            if len(payload) != sum(row["sizes"]) or len(row["sizes"]) != len(
                ranks[group]
            ):
                raise ValueError("Wrong number of images or bytes")
            candidates, start = [], 0
            for index_in_series, size in enumerate(row["sizes"], 1):
                source = payload[start : start + size]
                start += size
                store(originals / f"{key}-{index_in_series:02}.JPG", source)
                extension, data = clean(source)
                photo_id = digest(data)
                name = photo_id + extension
                store(opaque / name, data)
                ids.add(photo_id)
                names.add(name)
                candidates.append(
                    {"id": photo_id, "rank": ranks[group][index_in_series]}
                )
            scenes.append({"scene": key, "candidates": candidates})
            if number % 20 == 0:
                print(f"Verified {number}/{len(rows)} series", flush=True)
    collection = digest("\n".join(sorted(ids)).encode("ascii"))
    if (
        collection != COLLECTION_IDS[split]
        or {p.name for p in opaque.iterdir()} != names
    ):
        raise ValueError("Unexpected, missing or duplicate photos")
    reference = (
        json.dumps({"collection": collection, "scenes": scenes}, indent=2) + "\n"
    ).encode()
    if digest(reference) != REFERENCE_SHA256[split]:
        raise ValueError("Burst references changed")
    store(answer_key, reference)
    print(
        f"Verified {len(scenes)} bursts and {len(ids)} photos. Collection {collection}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="Private directory outside the checkout"
    )
    parser.add_argument("--split", choices=COLLECTION_IDS, required=True)
    parser.add_argument(
        "--offline", action="store_true", help="Require cached downloads"
    )
    args = parser.parse_args()
    prepare(args.directory, args.split, offline=args.offline)
