"""Reproduce the two separately held-out landscape studies with Poppler."""

import argparse
import json
import subprocess
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from PIL import Image, ImageChops

from evals.selection.assets import digest, fetch, store

from .prepare import verified

SOURCES = "0633cf43a567a4afa3b72f4995377d5a5795cd24a65894cabfeae1c2a2cde94d"
SELECTION = "383ff705697e15aef06fddadd88ec7ea5a97eb9e3f415a843da39e871c54b097"
PROJECTS = {
    "night": ("c971d503fe33f32d1130413fc464fa3fabffb57e2fbd7d333acb6d8a094b12e1", 126),
    "walks": ("4f7658595fb04ccfaa8e99de3c8a4442c2be75fcc2582a5e528fb8accedc28c5", 885),
}
CHECKS = (((48, 32), 12), ((144, 96), 24), ((320, 210), 30))


def frames(pdf: Path, entry: dict) -> Iterator[Image.Image]:
    """Extract native pixels without rendering captions. Apply printed orientations."""
    with TemporaryDirectory() as work:
        prefix = Path(work) / "frame"
        subprocess.run(["pdfimages", str(pdf), str(prefix)], check=True)
        paths = sorted(Path(work).glob("frame-*.ppm"))
        if len(paths) != entry["count"]:
            raise ValueError(f"Unexpected image count in {pdf.name}.")
        changes = entry["transforms"]
        for n, path in enumerate(paths, 1):
            if int(path.stem.split("-")[-1]) != n - 1:
                raise ValueError("Missing or reordered PDF frame.")
            with Image.open(path) as source:
                image = source.convert("RGB")
                if n in changes.get("flip_horizontal", []):
                    image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if n in changes.get("rotate_90_clockwise", []):
                    image = image.transpose(Image.Transpose.ROTATE_270)
                yield image


def match(folder: Path, gallery: list[Image.Image]) -> list[str]:
    """Require a single identical correspondence independently at three scales."""
    checks = [
        [print_.resize(size, Image.Resampling.LANCZOS) for print_ in gallery]
        for size, _ in CHECKS
    ]
    accepted = [[[] for _ in gallery] for _ in CHECKS]
    for path in folder.glob("*.png"):
        with Image.open(path) as candidate:
            for j, (size, threshold) in enumerate(CHECKS):
                sample = candidate.resize(size, Image.Resampling.LANCZOS)
                for i, reference in enumerate(checks[j]):
                    delta = ImageChops.difference(sample, reference).convert("L")
                    if (
                        100 * sum(delta.histogram()[threshold:])
                        <= 3 * size[0] * size[1]
                    ):
                        accepted[j][i].append(path.stem)
    if (
        not gallery
        or any(len(m) != 1 for m in accepted[0])
        or any(scale != accepted[0] for scale in accepted[1:])
        or len({m[0] for m in accepted[0]}) != len(gallery)
    ):
        raise ValueError("Ambiguous gallery match. Reject the entire study.")
    return sorted(m[0] for m in accepted[0])


def prepare(root: Path, *, offline: bool) -> None:
    specs = json.loads(
        verified(Path(__file__).with_name("landscape-sources.json"), SOURCES)
    )
    raw = root / "raw"
    answers = {}
    seen = set()
    for folder in (root, raw, *(root / name for name in PROJECTS)):
        if folder.is_symlink():
            raise ValueError("Choose a separate research directory.")
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)

    with httpx.Client(
        follow_redirects=True,
        trust_env=False,
        timeout=90,
        headers={
            "Accept-Encoding": "identity",
            "User-Agent": "PhotoScorerResearch/1.0",
        },
    ) as client:
        for name, (collection, count) in PROJECTS.items():
            target = root / name / "opaque"
            if target.is_symlink():
                raise ValueError("Unexpected link for a scoring directory.")
            target.mkdir(mode=0o700, exist_ok=True)
            keys = []
            for entry in specs[name]["pdfs"]:
                source = raw / entry["name"]
                fetch(
                    client,
                    source,
                    entry["url"],
                    entry["sha256"],
                    entry["size"],
                    offline=offline,
                )
                for image in frames(source, entry):
                    encoded = BytesIO()
                    image.save(encoded, format="PNG", compress_level=1)
                    data = encoded.getvalue()
                    key = digest(data)
                    if key in seen:
                        raise ValueError(
                            "Duplicate photograph in the landscape studies."
                        )
                    seen.add(key)
                    keys.append(key)
                    store(target / (key + ".png"), data)
            if (
                len(keys) != count
                or digest("\n".join(sorted(keys)).encode()) != collection
            ):
                raise ValueError(
                    f"Unexpected {name} frames. Check Poppler and Pillow versions."
                )

            gallery = []
            for item in specs[name]["previews"]:
                data = fetch(
                    client,
                    raw / (item["sha256"] + ".jpg"),
                    item["url"],
                    item["sha256"],
                    item["size"],
                    offline=offline,
                )
                with Image.open(BytesIO(data)) as preview:
                    gallery.append(preview.convert("RGB"))
            answers[name] = match(target, gallery)

    labels = (json.dumps(answers, sort_keys=True, indent=2) + "\n").encode()
    if digest(labels) != SELECTION:
        raise ValueError("Unexpected landscape selections.")
    store(root / "selection.json", labels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    prepare(args.root, offline=args.offline)
    print("Verified 1,011 photographs and 22 selections on two shoots.")
