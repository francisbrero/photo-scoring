"""Produce a self-contained, offline comparison of the two shipping backends."""

import argparse
import base64
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient

from .dataset import HERE, SPLITS, records, references, split_for, variant
from .metrics import read_scores, summarize


def thumbnail(path: Path) -> str:
    with Image.open(path) as source, BytesIO() as data:
        source.thumbnail((480, 480), Image.Resampling.LANCZOS)
        source.convert("RGB").save(data, format="JPEG", quality=83, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode()


def comparison(folder: Path, images: Path | None = None) -> dict:
    versions = {
        "quick": QuickClient.model_version,
        "local": QwenLocalClient.model_version.replace("local-review", "qwen"),
        "unblended": "unblended-v5",
    }
    dataset = {}
    labels = references()
    for split in SPLITS:
        rows = {name: row for name, row in labels.items() if split_for(name) == split}
        scores = {
            key: read_scores(folder / f"{version}-{split}.tsv")
            for key, version in versions.items()
        }
        stats = {key: summarize(data, split, 20) for key, data in scores.items()}
        if any(
            s["quality"] != scores[method][n]["quality"]
            for n, s in scores["quick"].items()
            for method in ("local", "unblended")
        ):
            raise ValueError(f"{split} has inconsistent technical measurements")
        pictures = {}
        if images:
            with TemporaryDirectory() as temp:
                pictures = {
                    r.filename: thumbnail(r.file_path)
                    for r in records(images, split, Path(temp))
                }
        dataset[split] = {
            "reference": rows,
            "scores": scores,
            "stats": stats,
            "variants": {n: variant(n) for n in rows} if split == "stress" else {},
            "pictures": pictures,
        }
    return dataset


def build(
    path: Path, images: Path | None = None, folder: Path = HERE / "results"
) -> None:
    data = comparison(folder, images)
    template = (HERE / "report.template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        template.replace("null /* EVALUATION_DATA */", payload), encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--data", type=Path, help="Include previews of the verified benchmark photos."
    )
    parser.add_argument("--results", type=Path, default=HERE / "results")
    args = parser.parse_args()
    build(args.out, args.data, args.results)
    print(f"Saved {args.out}")
