"""Reproduce the exact, unmarked contact sheet inputs and separate print choices."""

import argparse
import csv
import json
import zlib
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image

from evals.selection.assets import digest, fetch, store

SHEETS = "87e32af2212f6007a56b1ed35d309f97f758957b8843d93953ac0a93bd3cf272"
PRINTS = "07ba4e7f5f8ac0c9435f183a2496646465cb713382d0744430f4190851136948"
SELECTION = "9a993c48cc3c548cd9fb597bfeee21d0ff8b50b7f1f0c4f35b32ffcf0595c73b"

# The scorer can verify the full, unlabeled input sets without opening the key.
SHOOTS = {
    "bicycles": (
        "1c613d2947bffacfa0240d68dffee2c2eb39f665a4c5c909e73166cfe9c4876d",
        153,
    ),
    "pavement": (
        "cbf2ab118634fab8d889039179cf134bd1bace020752c6ada6f6e0442039d3b0",
        318,
    ),
    "lully": ("5e03e416ec28eff4bc383ddbca700619f510554a5795aaa7109a295442af78f6", 52),
    "gallery": (
        "cb8f3a10d5e7769f15e9fb5c7bfafc8e14b9b027e9afcfa03dff7b8efe971057",
        237,
    ),
}


def verified(path: Path, sha: str) -> bytes:
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if digest(data) != sha:
        raise ValueError(f"Unexpected contents for {path.name}.")
    return data


def crop(page: Image.Image, box: list[int], clockwise: int = 0) -> bytes:
    """Apply the same two-pixel inset to every frame. Strip all sheet metadata."""
    x0, y0, x1, y1 = box
    if (
        not (0 <= x0 < x1 <= page.width and 0 <= y0 < y1 <= page.height)
        or min(x1 - x0, y1 - y0) <= 4
    ):
        raise ValueError("Invalid contact sheet bounds.")
    rgb = page.crop((x0 + 2, y0 + 2, x1 - 2, y1 - 2)).convert("RGB")
    if clockwise not in (0, 90, 180, 270):
        raise ValueError("Expected a whole quarter-turn.")
    if clockwise:
        rgb = rgb.rotate(-clockwise, expand=True)
    pixels = Image.frombytes("RGB", rgb.size, rgb.tobytes())
    with BytesIO() as data:
        pixels.save(data, format="PNG", compress_level=1)
        return data.getvalue()


def embedded_jpeg(data: bytes, start: int, stop: int) -> Image.Image:
    with Image.open(BytesIO(data[start:stop])) as source:
        if source.format != "JPEG" or source.mode != "RGB":
            raise ValueError("Unexpected embedded photograph.")
        return source.copy()


def embedded_photo(data: bytes, span: list[int]) -> Image.Image:
    """Decode a JPEG or the one lossless RGB stream in the street project."""
    if len(span) == 2:
        return embedded_jpeg(data, *span)
    start, stop, width, height = span
    if width <= 0 or height <= 0:
        raise ValueError("Invalid embedded photo dimensions.")
    length = width * height * 3
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(data[start:stop], length + 1)
    if len(pixels) != length or not decoder.eof or decoder.unused_data:
        raise ValueError("Unexpected lossless RGB stream.")
    return Image.frombytes("RGB", (width, height), pixels)


def sheet_image(data: bytes, page: dict) -> Image.Image:
    """Rebuild the pinned PDF grids from their literal image byte ranges."""
    if "jpeg_ranges" not in page and "jpeg_strips" not in page:
        return Image.open(BytesIO(data))
    boxes = page["boxes"]
    sheet = Image.new("RGB", (max(b[3] for b in boxes), max(b[4] for b in boxes)))
    if "jpeg_strips" in page:
        # A stream may be one complete exposure or one of its vertical
        # sections. Join the pieces before applying the two-pixel inset.
        for start, stop, x, y in page["jpeg_strips"]:
            sheet.paste(embedded_jpeg(data, start, stop), (x, y))
        return sheet

    # Poppler identified the embedded photos in page order. Use the same cell
    # size for every exposure, regardless of the embedded image resolution.
    for cell, span in zip(boxes, page["jpeg_ranges"], strict=True):
        _, x, y, right, bottom = cell
        source = embedded_photo(data, span)
        tile = source.resize((right - x, bottom - y), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x, y))
    start, stop = page["icc_range"]
    sheet.info["icc_profile"] = zlib.decompress(data[start:stop])
    return sheet


def extract_sheets(
    root: Path,
    pages: list[dict],
    collections: dict[str, tuple[str, int]],
    *,
    offline: bool,
) -> dict[str, dict[str, str]]:
    """Reconstruct and verify the input sets without loading the selections."""
    raw = root / "raw"
    for folder in (root, raw, *(root / name for name in collections)):
        if folder.is_symlink():
            raise ValueError("Use a separate local directory.")
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    by_caption = {name: {} for name in collections}
    with httpx.Client(
        headers={
            "Accept-Encoding": "identity",
            "User-Agent": "PhotoScorerResearch/1.0",
        },
        trust_env=False,
        follow_redirects=True,
        timeout=60,
    ) as client:
        for page in pages:
            name = page["shoot"]
            target = root / name / "opaque"
            if target.is_symlink():
                raise ValueError("Unexpected link for a scoring directory.")
            target.mkdir(mode=0o700, exist_ok=True)
            suffix = (
                ".pdf" if "jpeg_ranges" in page or "jpeg_strips" in page else ".jpg"
            )
            data = fetch(
                client,
                raw / (page["sha256"] + suffix),
                page["url"],
                page["sha256"],
                page["size"],
                offline=offline,
            )
            with sheet_image(data, page) as source:
                sheet = source
                if page.get("profile"):
                    from PIL import ImageCms

                    profile = ImageCms.ImageCmsProfile(
                        BytesIO(source.info["icc_profile"])
                    )
                    if (
                        ImageCms.getProfileDescription(profile).strip()
                        != page["profile"]
                    ):
                        raise ValueError("Unexpected color profile.")
                    sheet = ImageCms.profileToProfile(
                        source, profile, ImageCms.createProfile("sRGB")
                    )
                for caption, *box in page["boxes"]:
                    if caption in by_caption[name]:
                        raise ValueError("Repeated caption in a contact sheet.")
                    png = crop(sheet, box, page.get("clockwise", {}).get(caption, 0))
                    key = digest(png)
                    store(target / (key + ".png"), png)
                    by_caption[name][caption] = key

    for name, (collection, n) in collections.items():
        ids = sorted(set(by_caption[name].values()))
        if (
            len(by_caption[name]) != n
            or len(ids) != n
            or digest("\n".join(ids).encode()) != collection
        ):
            raise ValueError(
                f"Unexpected image set for {name}. Check the Pillow version."
            )
    return by_caption


def prepare(root: Path, *, offline: bool) -> None:
    pages = json.loads(verified(Path(__file__).with_name("sheets.json"), SHEETS))
    by_caption = extract_sheets(root, pages, SHOOTS, offline=offline)
    selections = {name: [] for name in SHOOTS}
    prints = verified(Path(__file__).with_name("prints.tsv"), PRINTS)
    for row in csv.DictReader(prints.decode().splitlines(), delimiter="\t"):
        name = row["shoot"]
        selections[name].append(by_caption[name][row["caption"]])
    answers = {name: sorted(ids) for name, ids in selections.items()}
    encoded = (json.dumps(answers, sort_keys=True, indent=2) + "\n").encode()
    if digest(encoded) != SELECTION:
        raise ValueError("Unexpected photographer selections.")
    store(root / "selection.json", encoded)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    prepare(args.root, offline=args.offline)
    print("Verified 760 photographs and 42 selections on four shoots.")
