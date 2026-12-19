"""Fit and cross-validate the expanded editor without accessing a test collection."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.special import softmax

from photo_score.storage.cache import Cache
from photo_score.triage.editor import SiglipWeights, siglip_priorities

from . import expansion, expansion_albums
from .editor import choices, load_trips, reference
from .editor_albums import ROOT, folders
from .fit_editor import _features, _steps, cached_album, coefficients, source

# The extra scales control shrinkage relative to the original projection.
# Fold every scale into the export so ranking needs no training dependencies.
SCALES = {
    "RATING": (1, 0.25),
    "POOLED": (1152, 1.0),
    "BLOCK_9": (1152, 1.0),
    "BLOCK_18": (1152, 1.0),
    "VISION": (768, 0.5),
    "NEAR_POOLED": (1152, 2.0),
    "NEAR_VISION": (768, 1.25),
}


def contrast(vectors: np.ndarray, quality: np.ndarray) -> np.ndarray:
    """Compare each frame to other similar and well-rated alternatives."""
    logits = (vectors @ vectors.T) / 0.035 + quality.T
    np.fill_diagonal(logits, -np.inf)
    return vectors - softmax(logits, axis=1) @ vectors


def features(assessments: dict, scenes: dict) -> tuple[np.ndarray, ...]:
    """Keep the per-trip projections independent of all reference edits."""
    ids = list(assessments)
    quality = _features(np.array([[100 * a.score] for a in assessments.values()]))
    vision = np.array([scenes[k].vector() for k in ids])
    pooled, middle, late = np.array(
        [a.vectors() for a in assessments.values()]
    ).transpose(1, 0, 2)
    blocks = [
        quality,
        _features(pooled),
        _features(middle),
        _features(late),
        _features(vision),
        contrast(pooled, quality),
        contrast(vision, quality),
    ]
    x = np.column_stack(
        [a * scale for a, (_, scale) in zip(blocks, SCALES.values(), strict=True)]
    )
    return x / np.sqrt(2.0), pooled, middle, late, vision


def sample(assessments: dict, scenes: dict, edits: dict) -> tuple[np.ndarray, ...]:
    ids = list(assessments)
    labels = [
        [ids.index(k) for k in reference(ids, edits[name])]
        for name in ("primary", "repeat")
    ]
    x, pooled, _, _, vision = features(assessments, scenes)
    selected, masks, costs, weights = _steps(pooled, vision, labels)
    # Give the second five 80% of the weight of the first five in each edit.
    weights.reshape(2, 10)[:, 5:] = 0.8 / 2
    return x, selected, masks, costs, weights


def training_data() -> tuple[dict, dict, dict]:
    base = folders()
    extra = expansion_albums.folders(
        expansion_albums.EXPANSION, expansion_albums.manifest()
    )
    primary = choices()
    repeat = json.loads(Path(__file__).with_name("editor-repeat.json").read_text())
    additional = expansion.choices()
    if (
        set(base) & set(extra)
        or base.keys() != primary.keys()
        or base.keys() != repeat.keys()
        or extra.keys() != additional.keys()
    ):
        raise ValueError("Incomplete or overlapping development data.")
    edits = {k: {"primary": primary[k], "repeat": repeat[k]} for k in base} | additional
    original = Cache(ROOT / "eval.db")
    more = Cache(expansion_albums.EXPANSION / "eval.db")
    albums = {}
    samples = {}
    for key, photos in load_trips(base | extra).items():
        ids = sorted(r.image_id for r in photos)
        cache = original if key in base else more
        albums[key] = cached_album(cache, ids, key, use_siglip=True)
        if key != "ams":
            samples[key] = sample(*albums[key], edits[key])
    return albums, samples, edits


def fit(samples: dict, *, exclude: str | None = None) -> dict:
    values = coefficients([v for k, v in samples.items() if k != exclude])
    weights = {}
    pos = 0
    for name, (size, scale) in SCALES.items():
        block = values[pos : pos + size] * (scale / np.sqrt(2.0))
        weights[name] = float(block[0]) if size == 1 else tuple(block.tolist())
        pos += size
    if len(values) != pos:
        raise ValueError("Wrong number of fitted coefficients.")
    return weights


def parameters(w: dict) -> SiglipWeights:
    return SiglipWeights(
        w["RATING"],
        w["POOLED"],
        w["BLOCK_9"],
        w["BLOCK_18"],
        w["VISION"],
        (w["NEAR_POOLED"], w["NEAR_VISION"]),
    )


def cross_validate(albums: dict, samples: dict, edits: dict) -> dict:
    """Leave the entire trip and all its edits out of its fold."""
    ids = {}
    orders = {}
    for name, (assessments, scenes) in albums.items():
        model = parameters(fit(samples, exclude=name))
        ids[name] = list(assessments)
        orders[name] = list(siglip_priorities(assessments, scenes, weights=model))
    return expansion.evaluate(ids, orders, edits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cross-validate", action="store_true")
    args = parser.parse_args()
    albums, samples, edits = training_data()
    if args.cross_validate:
        print(json.dumps(cross_validate(albums, samples, edits), indent=2))
    else:
        print(
            source(fit(samples), recipe="fit_expansion", guide="EDITOR-EXPANSION"),
            end="",
        )
