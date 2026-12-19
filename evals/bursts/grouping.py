"""Stress-test optional grouping with coincident synthetic camera times."""

import argparse
import hashlib
import json
from datetime import datetime
from itertools import combinations
from math import comb
from pathlib import Path
from unittest.mock import patch

from evals.selection.ranking import opaque_photos, rank_collections
from photo_score.storage.cache import Cache
from photo_score.triage import groups
from photo_score.triage.selection import prioritize_groups, visual_groups

from .__main__ import measure
from .prepare import COLLECTION_IDS, REFERENCE_SHA256, index


def predict(root: Path, split: str) -> dict[str, list[list[str]]]:
    """Use only the opaque folder. Every pair gets the same time advantage."""
    size = sum(len(row["sizes"]) for row in index(split))
    photos = opaque_photos(root, COLLECTION_IDS[split], size)
    # The opaque files have no EXIF. Never add timestamps to files or caches.
    with patch.object(groups, "capture_time", return_value=datetime(2026, 1, 1)):
        measured = {
            photo.image_id: groups.fingerprint(photo.file_path)
            for photo in sorted(photos, key=lambda p: p.image_id)
        }
    legacy = {
        key: value.model_copy(update={"tiles": None}) if value else None
        for key, value in measured.items()
    }
    return {
        "edges": groups.group_fingerprints(legacy),
        "reframes": groups.group_fingerprints(measured),
    }


def counts(stacks: list[list[str]], scenes: list[dict]) -> dict[str, int]:
    """Compare every pair actually shown as alternatives, including larger stacks."""
    membership = {
        frame["id"]: scene["scene"] for scene in scenes for frame in scene["candidates"]
    }
    images = [key for stack in stacks for key in stack]
    if len(images) != len(membership) or set(images) != set(membership):
        raise ValueError("Expected each photograph exactly once.")
    total = sum(comb(len(scene["candidates"]), 2) for scene in scenes)
    same = mixed = 0
    for stack in stacks:
        for a, b in combinations(stack, 2):
            if membership[a] == membership[b]:
                same += 1
            else:
                mixed += 1
    return {
        "photos": len(images),
        "series": len(scenes),
        "possible_pairs": total,
        "same_series": same,
        "different_series": mixed,
        "mixed_stacks": sum(len({membership[k] for k in row}) > 1 for row in stacks),
    }


def ranking_orders(
    root: Path, split: str, predictions: dict[str, list[list[str]]]
) -> dict[str, dict[str, list[str]]]:
    """Reorder each full, untimed ranking using the same four grouping policies."""
    size = sum(map(len, predictions["reframes"]))
    photos = opaque_photos(root, COLLECTION_IDS[split], size)
    original = visual_groups(photos, Cache(root / "eval.db"))
    policies = {"no_clock": original, **predictions}
    ids = {p.image_id for p in photos}
    orders = {}
    for label, backend, criterion in (
        ("Library", "quick", "portfolio"),
        ("Apple Vision", "apple", "keepers"),
        ("Travel highlights", "apple-highlights", "keepers"),
    ):
        order = rank_collections(root, [("all", photos)], backend, criterion)["all"]
        if len(order) != size or set(order) != ids:
            raise ValueError(f"{label} needs a complete ranking for this comparison.")
        orders[label] = {"ungrouped": order}
        for policy, stacks in policies.items():
            orders[label][policy] = prioritize_groups(order, stacks)[0]
    return orders


def selection_counts(order: list[str], scenes: list[dict]) -> dict:
    """Report exact winners separately from distinct series at each cutoff."""
    report = measure(scenes, order, [])
    short = set(order[: len(order) // 20])
    return {
        "reviews_5": len(short),
        "hits_5": sum(
            frame["rank"] == 1 and frame["id"] in short
            for scene in scenes
            for frame in scene["candidates"]
        ),
        "series_5": sum(
            any(frame["id"] in short for frame in scene["candidates"])
            for scene in scenes
        ),
        "reviews_30": report["reviewed"],
        "hits_30": report["hits"],
        "series_30": report["scenes_reviewed"],
        "to_90": report["to_90"],
    }


def run(root: Path, split: str, *, freeze: bool, selection: bool = False) -> dict:
    predictions = predict(root, split)
    digest = hashlib.sha256(
        json.dumps(predictions, sort_keys=True).encode()
    ).hexdigest()
    result: dict = {"digest": digest}
    orders = {}
    if selection:
        orders = ranking_orders(root, split, predictions)
        result["orders_digest"] = hashlib.sha256(
            json.dumps(orders, sort_keys=True).encode()
        ).hexdigest()
    if freeze:
        return result
    labels = (root / "private" / "reference.json").read_bytes()
    if hashlib.sha256(labels).hexdigest() != REFERENCE_SHA256[split]:
        raise ValueError("The reference file does not match this split.")
    scenes = json.loads(labels)["scenes"]
    result.update({key: counts(rows, scenes) for key, rows in predictions.items()})
    if orders:
        result["selection"] = {
            label: {k: selection_counts(v, scenes) for k, v in policies.items()}
            for label, policies in orders.items()
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--split", choices=COLLECTION_IDS, required=True)
    parser.add_argument(
        "--freeze", action="store_true", help="Hash groups without the key."
    )
    parser.add_argument(
        "--selection",
        action="store_true",
        help="Also rank with local estimates, Apple Vision and Travel highlights (macOS 15+).",
    )
    args = parser.parse_args()
    result = run(args.root, args.split, freeze=args.freeze, selection=args.selection)
    print(json.dumps(result, indent=2))
