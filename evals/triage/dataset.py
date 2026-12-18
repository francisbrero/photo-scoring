"""Download only the public evaluation inputs and verify their identity."""

import argparse
import csv
import hashlib
import random
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from PIL import Image, ImageFilter

from photo_score.ingestion.discover import compute_image_id
from photo_score.storage.models import ImageRecord

HERE = Path(__file__).parent
DIV2K = "https://data.vision.ee.ethz.ch/cvl/DIV2K/DIV2K_valid_HR.zip"
KODAK = "https://r0k.us/graphics/kodak/kodak/"
ARCHIVE_HASH = "20dd31fd84d777bc1cf5d6b7654a3f569c0aec74458ae094122ad1d0489900fc"
CONDITIONS = ("blur", "noise", "dark", "clipped")
SPLITS = ("dev", "holdout", "stress")


def manifest() -> dict[str, str]:
    lines = (HERE / "images.sha256").read_text().splitlines()
    return {path: digest for digest, path in (line.split() for line in lines)}


def references() -> dict[str, dict[str, str]]:
    with (HERE / "reference.tsv").open(encoding="utf-8") as handle:
        return {row["file"]: row for row in csv.DictReader(handle, delimiter="\t")}


def split_for(name: str) -> str:
    if name.startswith("kodim"):
        return "stress"
    return "dev" if int(Path(name).stem) <= 840 else "holdout"


def _fetch(path: Path, url: str, expected: str) -> None:
    if path.exists():
        if compute_image_id(path) != expected:
            raise ValueError(
                f"{path} differs from the reference. Choose a clean directory."
            )
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    with urlopen(url, timeout=180) as source, part.open("wb") as file:
        while chunk := source.read(1024 * 1024):
            file.write(chunk)
    if compute_image_id(part) != expected:
        raise ValueError(f"Unexpected download for {path.name}")
    part.replace(path)


def download(root: Path) -> None:
    archive = root / "DIV2K_valid_HR.zip"
    _fetch(archive, DIV2K, ARCHIVE_HASH)
    with ZipFile(archive) as inputs:
        for relative, digest in manifest().items():
            dest = root / relative
            if relative.startswith("kodak/"):
                _fetch(dest, KODAK + dest.name, digest)
            elif not dest.exists():
                data = inputs.read(relative)
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(f"Unexpected archive entry {relative}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            elif compute_image_id(dest) != digest:
                raise ValueError(f"Unexpected content at {dest}")


def degrade(source: Image.Image, condition: str, seed: int) -> Image.Image:
    """One reproducible technical defect per Kodak original, with no crop."""
    if condition == "blur":
        return source.filter(ImageFilter.GaussianBlur(radius=5))
    if condition == "noise":
        pixels = random.Random(seed).randbytes(source.width * source.height * 3)
        return Image.blend(source, Image.frombytes("RGB", source.size, pixels), 0.42)
    if condition == "dark":
        return source.point(lambda p: int(p * 0.22))
    if condition == "clipped":
        return source.point(lambda p: min(255, int(p * 2.1) + 20))
    raise ValueError(condition)


def variant(name: str) -> str:
    index = int(Path(name).stem.removeprefix("kodim")) - 1
    return f"{CONDITIONS[index % len(CONDITIONS)]}-{name}"


def _record(path: Path, digest: str) -> ImageRecord:
    return ImageRecord(
        image_id=digest, file_path=path, filename=path.name, relative_path=path.name
    )


def records(root: Path, split: str, scratch: Path) -> list[ImageRecord]:
    photos = []
    for relative, digest in manifest().items():
        path = root / relative
        if split_for(path.name) != split:
            continue
        if compute_image_id(path) != digest:
            raise ValueError(f"Reference image changed: {relative}")
        photos.append(_record(path, digest))
    if split == "stress":
        for i, original in enumerate(photos.copy()):
            path = scratch / variant(original.filename)
            condition = path.name.split("-")[0]
            with Image.open(original.file_path) as source:
                degrade(source.convert("RGB"), condition, i).save(path)
            photos.append(_record(path, compute_image_id(path)))
    return photos


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    download(parser.parse_args().directory)
    print("Verified 100 DIV2K originals and 24 Kodak originals.")
