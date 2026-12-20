"""Make a local visual audit. The file embeds photos and must stay private."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image

from photo_score.inference.image_utils import encode_image_base64, prepare_preview
from photo_score.storage.models import ImageRecord

from .editor import choices, inputs, reference
from .editor_albums import ROOT
from .editor_report import orders


def _preview(photo: ImageRecord, size: int = 580) -> str:
    photo.require_current()
    with Image.open(photo.file_path) as source:
        if source.format == "JPEG":
            source.draft("RGB", (size, size))
        with prepare_preview(source) as image:
            image.thumbnail((size, size), Image.Resampling.LANCZOS)
            data, _ = encode_image_base64(image, quality=80)
    photo.require_current()
    return data


def album(
    name: str,
    photos: list[ImageRecord],
    picks: list[str],
    rankings: dict[str, list[str]],
    *,
    repeats: dict[str, list[str]] | None = None,
    panel: list[list[str]] | None = None,
    preview_size: int = 580,
) -> dict:
    """Replace identifiers with local indices before embedding any data."""
    frames = sorted(photos, key=lambda p: p.image_id)
    indexes = {p.image_id: i for i, p in enumerate(frames)}
    if (
        len(indexes) != len(frames)
        or not picks
        or len(set(picks)) != len(picks)
        or not set(picks) <= indexes.keys()
        or not rankings
        or any(sorted(order) != list(indexes) for order in rankings.values())
    ):
        raise ValueError("A visual audit needs exact picks and complete rankings.")
    item = {
        "name": name,
        "files": [p.filename for p in frames],
        "previews": [_preview(p, preview_size) for p in frames],
        "picks": [indexes[key] for key in picks],
        "orders": {
            method: [indexes[key] for key in order]
            for method, order in rankings.items()
        },
    }
    if panel is not None:
        if (
            repeats is not None
            or len(panel) < 2
            or panel[0] != picks
            or any(
                len(row) != len(picks)
                or len(set(row)) != len(row)
                or not set(row) <= indexes.keys()
                for row in panel
            )
        ):
            raise ValueError("A panel must start with the first edit and use one size.")
        item["panel"] = [[indexes[key] for key in row] for row in panel]
    if repeats is not None:
        if repeats.keys() != {"same", "shuffled"} or any(
            len(row) != len(picks)
            or len(set(row)) != len(row)
            or not set(row) <= indexes.keys()
            for row in repeats.values()
        ):
            raise ValueError(
                "Both repeat editors must choose the same number of frames."
            )
        item["repeats"] = {
            key: [indexes[pick] for pick in row] for key, row in repeats.items()
        }
    return item


def write_gallery(
    dest: Path, albums: list[dict], note: str, *, replay: bool = False
) -> None:
    if dest.suffix.lower() != ".html" or dest.is_symlink() or not albums:
        raise ValueError("Choose a new HTML file for the local photo review.")
    if dest.exists():
        raise FileExistsError(dest)
    template = (
        Path(__file__).with_name("editor-gallery.html").read_text(encoding="utf-8")
    )
    before, after = template.split("__DATA__")
    payload = {"albums": albums, "note": note, "replay": replay}
    dest.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with NamedTemporaryFile("w", dir=dest.parent, encoding="utf-8") as f:
        # Several thousand previews can exceed 200 MiB. Keep a single copy.
        f.write(before)
        for part in json.JSONEncoder(ensure_ascii=False).iterencode(payload):
            f.write(part.replace("<", r"\u003c"))
        f.write(after)
        f.flush()
        dest.hardlink_to(f.name)


def generate(root: Path, dest: Path) -> None:
    results = orders(root)
    photos = inputs(test=True)
    labels = choices(test=True)
    cities = {"ist": "Istanbul", "nyc": "New York"}
    albums = [
        album(cities[key], photos[key], reference(ids, labels[key]), order["plain"])
        for key, (ids, order) in results.items()
    ]
    write_gallery(
        dest,
        albums,
        (
            "The AI editor chose ten pictures per trip before either ranking ran. "
            "The primary test used Travel editor · SigLIP with 30 slots per trip. "
            "It found nine on each. With ten slots it found five on each. "
            "In the six-trip follow-up only one more trip reached nine within 30 slots."
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=ROOT / "RESULTS.html")
    args = parser.parse_args()
    generate(args.cache_dir, args.out)
