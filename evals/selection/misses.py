"""Make a private, offline review of missed frames and the nearest suggestion."""

import argparse
import json
import os
from collections.abc import Sequence
from pathlib import Path

from photo_score.inference.local import siglip
from photo_score.storage.cache import Cache
from photo_score.triage.selection import saved_prediction, saved_scene
from photo_score.triage.similarity import cosine_rows

from .editor import reference
from .editor_gallery import _preview
from .expansion_albums import EXPANSION
from .repeatability import load_study


def closest(
    missed: int,
    shortlist: Sequence[int],
    images: Sequence[Sequence[float]],
    scenes: Sequence[Sequence[float]],
) -> int:
    """Compare only with the charged shortlist. Break ties in rank order."""
    if not shortlist or missed in shortlist or len(images) != len(scenes):
        raise ValueError("Expected a missed photo and its original shortlist.")
    a = cosine_rows(images)(missed)
    b = cosine_rows(scenes)(missed)
    return max(shortlist, key=lambda i: a[i] + b[i])


def collect(
    root: Path = EXPANSION, *, second_pass: bool = False, visual: bool = False
) -> list[dict]:
    manifest, trips, orders, first, repeats = load_study(
        root, second_pass=second_pass, visual=visual
    )
    cache = Cache(root / "eval.db")
    misses = []
    for key, photos in trips.items():
        ordered = orders[key]
        photos = sorted(photos, key=lambda p: p.image_id)
        ids = [p.image_id for p in photos]
        if sorted(ordered) != ids:
            raise ValueError("Every photo must be ranked for this diagnostic.")
        picks = reference(ids, first[key]["primary"])
        shortlist = [ids.index(k) for k in ordered[:30]]
        visuals, scenes = [], []
        for image in ids:
            value = saved_prediction(image, cache, (siglip.MODEL, siglip.REVISION))
            scene = saved_scene(image, cache)
            if not isinstance(value, siglip.Assessment) or scene is None:
                raise ValueError("Missing visual features.")
            visuals.append(value.vectors()[0])
            scenes.append(scene.vector())
        for pick in picks:
            i = ids.index(pick)
            if i in shortlist:
                continue
            j = closest(i, shortlist, visuals, scenes)
            votes = sum(i + 1 in cells[:10] for cells in repeats[key].values())
            misses.append(
                {
                    "trip": key[1:],
                    "votes": 1 + votes,
                    "reference": picks.index(pick) + 1,
                    "rank": ordered.index(pick) + 1,
                    "nearest": shortlist.index(j) + 1,
                    "also_picked": ids[j] in picks,
                    "credit": manifest[key]["credit"],
                    "license": manifest[key]["license"],
                    "photos": [
                        {"file": photos[pos].filename, "preview": _preview(photos[pos])}
                        for pos in (i, j)
                    ],
                }
            )
    return misses


def write_review(
    path: Path, rows: list[dict], *, second_pass: bool = False, visual: bool = False
) -> None:
    if path.suffix.lower() != ".html" or path.is_symlink():
        raise ValueError("Choose a new local HTML file for the photo comparison.")
    template = Path(__file__).with_name("misses.html").read_text(encoding="utf-8")
    study = "0.6.2 · Trips 17–32" if second_pass else "0.6.1 · Trips 1–16"
    template = template.replace(
        "__STUDY__", "+ Qwen · Trips 33–45" if visual else study
    )
    payload = json.dumps(rows, allow_nan=False).replace("<", r"\u003c")
    with open(
        path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)
    ) as f:
        f.write(template.replace("__PAIRS__", payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--second-pass", action="store_true", help="Review 0.6.2 on trips 17–32."
    )
    mode.add_argument(
        "--visual", action="store_true", help="Review SigLIP + Qwen on trips 33–45."
    )
    args = parser.parse_args()
    trial = dict(second_pass=args.second_pass, visual=args.visual)
    write_review(args.out, collect(**trial), **trial)
