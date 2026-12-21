"""Reproduce the two prospective rankings without reading any editor choices."""

import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from photo_score.inference.local import qwen_vision, scene_models, scene_stages, siglip
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage import opening_ensemble, second_pass, selection

from . import editor, expansion_albums, joint_audit

Weights = dict[str, np.ndarray]


def _stages(key: str, cache: Cache) -> scene_stages.Assessment | None:
    saved = cache.get_inference(key, scene_stages.MODEL, scene_stages.REVISION)
    if saved is None:
        return None
    return scene_stages.Assessment.model_validate(saved.raw_response)


def scene_prediction(
    record: ImageRecord, cache: Cache, model: scene_models.SceneModels
) -> bool:
    """Get both representations in one pass. A warm baseline must be identical."""
    record.require_current()
    key = record.image_id
    pair = (scene_models.MODEL, scene_models.REVISION)
    before = selection.saved_prediction(key, cache, pair)
    stages = _stages(key, cache)
    if before is not None and stages is not None:
        return True
    model.load()
    with (
        Image.open(record.file_path) as source,
        ImageOps.exif_transpose(source) as image,
    ):
        a, b, pe, fg = model.encoder.encode_with_stages(image)
    regular = scene_models.Assessment.from_vectors(a, b)
    extra = scene_stages.Assessment.from_vectors(pe, fg)
    record.require_current()
    if (before is not None and before != regular) or (
        stages is not None and stages != extra
    ):
        raise ValueError("Existing scene measurements changed on replay.")
    if before is None:
        cache.store_inference(key, *pair, regular.model_dump())
    if stages is None:
        cache.store_inference(
            key, scene_stages.MODEL, scene_stages.REVISION, extra.model_dump()
        )
    return False


def close_pairs(
    order: list[int], pooled: np.ndarray, vision: np.ndarray
) -> list[list[int]]:
    """One-based digest positions of every pair above the frozen cutoff."""
    indices = sorted(order[:5])
    first = np.array(indices) - 1
    v, p = vision[first], pooled[first]
    vv, pp = v @ v.T, p @ p.T
    return [
        [indices[i], indices[j]]
        for i, j in combinations(range(5), 2)
        if vv[i, j] > 0.8 or (vv[i, j] + pp[i, j]) / 2 > 0.8
    ]


def _album(
    records: list[ImageRecord],
    cache: Cache,
    weights: Weights,
    baseline: dict[str, float],
) -> dict:
    keys = sorted({p.image_id for p in records})
    if len(keys) != 100 or len(records) != 100:
        raise ValueError("Expected 100 distinct photos per trip.")

    def saved(module):
        pair = module.MODEL, module.REVISION
        return {k: selection.saved_prediction(k, cache, pair) for k in keys}

    photos = saved(siglip)
    qwen = saved(qwen_vision)
    features = saved(scene_models)
    scenes = {k: selection.saved_scene(k, cache) for k in keys}
    stages = {k: _stages(k, cache) for k in keys}
    if any(
        v is None
        for group in (photos, qwen, features, scenes, stages)
        for v in group.values()
    ):
        raise ValueError("Incomplete saved comparison. No substitutes are allowed.")
    index = {k: i for i, k in enumerate(keys, 1)}
    pooled = np.asarray([photos[k].vectors()[0] for k in keys], dtype=float)
    vision = np.asarray([scenes[k].vector() for k in keys], dtype=float)
    results, pairs = {}, {}
    for name in joint_audit.METHODS:
        opening = (
            opening_ensemble.Opening(weights, stages)
            if name == joint_audit.CANDIDATE
            else None
        )
        values = second_pass.priorities(
            keys,
            photos,
            scenes,
            None,
            None,
            qwen=qwen,
            scene_features=features,
            opening=opening,
        )
        if opening is None and values != baseline:
            raise ValueError("Reference ranking disagrees with Scene coverage.")
        ranked = selection.rank_photos(records, values, cache).ordered
        results[name] = order = [index[p.image_id] for p in ranked]
        if sorted(order) != list(range(1, 101)):
            raise ValueError("The opening omitted a photo.")
        pairs[name] = close_pairs(order, pooled, vision)
    return {"orders": results, "pairs": pairs}


def orders(
    trips: dict[str, list[ImageRecord]],
    cache: Cache,
    model_path: Path,
    *,
    saved_only: bool = True,
) -> dict:
    """Compare complete rankings using the same measurements for both."""
    with model_path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != joint_audit.MODEL_SHA256:
            raise ValueError("Expected the frozen joint opening model.")
    records = [
        p.model_copy(update={"relative_path": f"{key}/{p.filename}"})
        for key, group in trips.items()
        for p in group
    ]
    if not records or len({p.image_id for p in records}) != len(records):
        raise ValueError("Need distinct photos in each collection.")
    if not saved_only:
        model = scene_models.SceneModels()
        for photo in records:
            scene_prediction(photo, cache, model)
        del model
    baseline, hits = selection.keeper_ratings(
        records, cache, mode="apple-scenes", per_folder=True, saved_only=saved_only
    )
    if set(baseline) != {p.image_id for p in records} or (
        saved_only and hits != len(records)
    ):
        raise ValueError("Missing or incomplete baseline measurements.")
    weights = opening_ensemble.load(model_path)
    return {
        key: _album(
            group, cache, weights, {p.image_id: baseline[p.image_id] for p in group}
        )
        for key, group in trips.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=expansion_albums.EXPANSION)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument(
        "--infer", action="store_true", help="Calculate missing local measurements."
    )
    args = parser.parse_args()
    if not args.infer and not args.cache.is_file():
        parser.error("Pass --infer to create a new local cache.")
    trips = editor.load_trips(
        expansion_albums.folders(args.root, joint_audit.manifest())
    )
    result = orders(trips, Cache(args.cache), args.model, saved_only=not args.infer)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
