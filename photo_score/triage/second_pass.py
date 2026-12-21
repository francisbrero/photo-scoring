"""Offline travel edit trained from short and extended sets of choices.

The frozen research calculation in evals.selection.contenders uses SciPy and
full pairwise matrices. Here a batch sees every other photo on the trip, but
only a bounded number of similarity rows are resident at a time.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np

from photo_score.inference.local import apple, qwen_vision, scene_models, siglip

from . import coverage, joint_opening, opening_ensemble
from .editor import _inclusion, _rank
from .opening import refine, relink

# Keep these in the order used in evals.selection.fit_expansion.
_WIDTHS = (1, 1152, 1152, 1152, 768, 1152, 768)
_SCALES = (0.25, 1.0, 1.0, 1.0, 0.5, 2.0, 1.25)
_VIEWS = (4, 1, 3, 2)  # Vision, pooled, late, early
_BATCH = 64
WEIGHTS = Path(__file__).with_name("_second_pass.npz")
VISUAL_WEIGHTS = Path(__file__).with_name("_visual.npz")
OPENING_WEIGHTS = Path(__file__).with_name("_opening.npz")


@dataclass(frozen=True)
class _Model:
    projections: list[np.ndarray]
    basis: list[np.ndarray]
    signs: np.ndarray | None
    readout: np.ndarray
    visual: np.ndarray | None


@cache
def _model(visual: bool = False) -> _Model:
    """Load fitted numeric coefficients only. No model runtime is required."""
    with np.load(VISUAL_WEIGHTS if visual else WEIGHTS, allow_pickle=False) as data:
        w = np.column_stack([data[k] for k in ("wide", "original", "linear")])
        signs = data["signs"]
        basis = data["basis"].astype(float).T
        head = data["calibration"]
        extra = data["visual"] if visual else None
    if (
        w.shape != (sum(_WIDTHS), 3)
        or basis.shape != (sum(_WIDTHS[1:5]), 128)
        or signs.shape != (128,)
        or head.shape != ((381, 2) if visual else (212,))
        or (visual and (extra.shape != (6145,) or not np.isfinite(extra).all()))
        or not all(np.isfinite(v).all() for v in (w, basis, signs, head))
    ):
        raise ValueError("Invalid travel editor weights.")
    # In the quadratic projection the four directions are pooled, Vision,
    # late and early. Reorder them once to match the four feature blocks.
    pooled, vision, late, early = np.split(basis, np.cumsum([1152, 768, 1152]))
    return _Model(
        np.split(w, np.cumsum(_WIDTHS)[:-1]),
        [pooled, early, late, vision],
        signs,
        head,
        extra,
    )


@cache
def _opening_model() -> _Model:
    """The short edit has two linear projections and no quadratic term."""
    with np.load(OPENING_WEIGHTS, allow_pickle=False) as data:
        w = np.column_stack((data["wide"], data["original"]))
        visual, head = data["visual"], data["readout"]
    if (
        w.shape != (sum(_WIDTHS), 2)
        or visual.shape != (6145,)
        or head.shape != (381, 2)
        or not all(np.isfinite(v).all() for v in (w, visual, head))
    ):
        raise ValueError("Invalid opening edit weights.")
    return _Model(np.split(w, np.cumsum(_WIDTHS)[:-1]), [], None, head, visual)


def _standard(x: np.ndarray) -> np.ndarray:
    return (x - x.mean()) / max(1e-8, x.std())


def _percentiles(x: np.ndarray) -> np.ndarray:
    """Average ties and express rank on the 100-frame training scale."""
    _, inverse, counts = np.unique(x, return_counts=True, return_inverse=True)
    mid = counts.cumsum() - (counts - 1) / 2
    return mid[inverse.ravel()] * (100 / len(x))


def _softmax(x: np.ndarray) -> np.ndarray:
    x -= x.max(axis=1, keepdims=True)
    np.exp(x, out=x)
    return x / x.sum(axis=1, keepdims=True)


def _others(sim: np.ndarray, start: int) -> np.ndarray:
    result = sim.copy()
    row = np.arange(len(sim))
    result[row, row + start] = -np.inf
    return result


def _project(
    vectors: list[np.ndarray],
    quality: np.ndarray,
    model: _Model,
    cancelled: Callable[[], bool] | None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Project one view at a time instead of concatenating 6,145 features."""
    n = len(quality)
    parts = np.empty((7, n, model.projections[0].shape[1]))
    parts[0] = quality[:, None] * model.projections[0] * (_SCALES[0] / np.sqrt(2))
    norms = np.empty((4, n))
    hidden = np.zeros((n, len(model.signs))) if model.signs is not None else None
    for k, view in enumerate(vectors, 1):
        if cancelled and cancelled():
            return None
        centered = view - view.mean(axis=0)
        centered /= max(1e-6, np.sqrt(np.mean(np.sum(centered**2, axis=1))))
        norms[k - 1] = np.linalg.norm(centered, axis=1)
        centered *= _SCALES[k] / np.sqrt(2)
        parts[k] = centered @ model.projections[k]
        if hidden is not None:
            centered /= np.maximum(1e-8, np.linalg.norm(centered, axis=1))[:, None]
            hidden += centered @ model.basis[k - 1] * 0.5
    for k, view in enumerate((vectors[0], vectors[3]), 5):
        # The projection is linear, so compare three numbers per neighbor
        # rather than making a second copy of every visual feature.
        raw = view @ model.projections[k] * (_SCALES[k] / np.sqrt(2))
        for start in range(0, n, _BATCH):
            if cancelled and cancelled():
                return None
            b = slice(start, start + _BATCH)
            sim = _others(view[b] @ view.T, start)
            parts[k, b] = raw[b] - _softmax(sim / 0.035 + quality) @ raw
    logits = parts.sum(axis=0)
    if hidden is not None:
        logits[:, 2] += (hidden**2) @ model.signs
    return parts, norms, logits


def _local_features(
    sim: np.ndarray,
    start: int,
    scores: np.ndarray,
    quality: np.ndarray,
    chances: np.ndarray,
    *,
    rivals: bool,
    neighborhood: bool,
    neighbor_scores: np.ndarray | None = None,
) -> tuple[np.ndarray, list[np.ndarray], list[np.ndarray], list[np.ndarray]]:
    """Compare a block of candidates to the rest of the folder.

    Use a fixed number of nearest rivals and normalize sums to the expected
    mass of 99 alternatives. Sparse folders use their last available neighbor.
    """
    s = _others(sim, start)
    n = len(scores)
    factor = 99 / (n - 1)
    here = scores[start : start + len(sim)]
    delta = scores - here[:, None]
    better = 1 / (1 + np.exp(np.clip(-2 * delta, -700, 700)))
    near = np.maximum(0, (s - 0.7) / 0.3)
    penalty = np.sqrt((near**2) @ chances * factor)
    indices = n - np.minimum([1, 2, 5, 15], n - 1)
    best, second, fifth, fifteenth = np.partition(s, indices, axis=1)[:, indices].T
    # Standardize the two placeholder columns across all rows after batching.
    mean = sim.mean(axis=1)
    summary = [best, mean, mean, best, best - second, fifth, fifteenth]
    alternatives = []
    if rivals:
        for t in (0.015, 0.05, 0.15):
            basic = _softmax(s / t)
            strong = _softmax(s / t + scores)
            alternatives.extend(
                [
                    basic @ scores,
                    basic @ quality,
                    strong @ scores,
                    strong @ quality,
                    np.linalg.norm(strong, axis=1),
                    np.log1p(factor * np.exp((s - 0.85) / t + delta).sum(axis=1)),
                ]
            )
        for threshold in (0.55, 0.70, 0.80, 0.90):
            related = np.maximum(0, (s - threshold) / (1 - threshold))
            alternatives.extend(
                [
                    np.sqrt((related**2) @ chances[:, 0] * factor),
                    np.log1p(factor * (related > 0).sum(axis=1)),
                    (related * better).max(axis=1),
                ]
            )
    neighbors = []
    if neighborhood:
        if neighbor_scores is not None:
            # The combined model compares alternatives in Qwen alone, then
            # measures their neighborhoods on the mean of both projections.
            scores = neighbor_scores
            here = scores[start : start + len(sim)]
            delta = scores - here[:, None]
            better = 1 / (1 + np.exp(np.clip(-2 * delta, -700, 700)))
        average = (sim.sum(axis=1) - sim.diagonal(offset=start)) / n
        for t in (0.04, 0.15):
            w = _softmax(s / t + scores)
            similarity = (w * sim).sum(axis=1)
            top = scores[w.argmax(axis=1)]
            neighbors.extend(
                [
                    similarity,
                    top,
                    top - here,
                    average - similarity,
                    np.linalg.norm(w, axis=1),
                ]
            )
        neighbors.extend(
            [
                (near**1.5 * better).max(axis=1),
                np.log1p(factor * (near**2).sum(axis=1)),
                np.log1p(factor * np.exp((s - 0.8) / 0.03 + delta).sum(axis=1)),
            ]
        )
    return penalty, summary, alternatives, neighbors


def _features(
    model: _Model,
    vectors: list[np.ndarray],
    ratings: np.ndarray,
    people: np.ndarray,
    cancelled: Callable[[], bool] | None,
) -> tuple[np.ndarray | None, np.ndarray] | None:
    n = len(ratings)
    quality = _standard(ratings)
    projected = _project(vectors, _standard(100 * ratings), model, cancelled)
    if projected is None:
        return None
    parts, norms, logits = projected
    wide, short = logits.T[:2]
    chances = np.column_stack([_inclusion(col.tolist()) for col in logits.T])
    penalties = np.empty((2, n, logits.shape[1]))
    summaries = np.empty((5, 7, n))
    rivals = np.empty((3, 30, n))
    neighbors = np.empty((4, 13, n))
    for start in range(0, n, _BATCH):
        b = slice(start, start + _BATCH)
        for k in range(5):
            if cancelled and cancelled():
                return None
            if k < 4:
                view = vectors[_VIEWS[k] - 1]
                sim = view[b] @ view.T
                if k == 0:
                    joint = sim * 0.5
                elif k == 1:
                    joint += sim * 0.5
            else:
                sim = joint
            costs, summary, alt, nearby = _local_features(
                sim,
                start,
                wide,
                quality,
                chances,
                rivals=k in (0, 1, 4),
                neighborhood=k < 4,
            )
            summaries[k, :, b] = summary
            if k < 2:
                penalties[k, b] = costs
            if alt:
                rivals[2 if k == 4 else k, :, b] = alt
            if nearby:
                neighbors[k, :, b] = nearby
    for s in summaries:
        s[2] = _standard(s[1])
        s[3] = _standard(s[0])
    for h in neighbors:
        h[-2] = _standard(h[-2])
    costs = penalties.sum(axis=0) * 0.25
    wide_z, short_z = _standard(wide), _standard(short)
    # Keep the exact column order of the fitted logistic readout.
    fields = [
        wide,
        wide_z,
        quality,
        *penalties[:, :, 0],
        ratings,
        people,
        _percentiles(wide),
        wide - np.sort(wide)[-max(1, n // 10)],
        *parts[1:, :, 0],
    ]
    for j, k in enumerate(_VIEWS):
        fields.extend([norms[k - 1], summaries[j, 1]])
    fields.extend(
        [
            *summaries.reshape(-1, n),
            *rivals.reshape(-1, n),
            wide_z - short_z,
            short,
            short_z,
            quality,
            short_z - costs[:, 1],
            wide_z - costs[:, 0],
            *parts[1:, :, 1],
            *neighbors.reshape(-1, n),
        ]
    )
    first = None
    if model.signs is not None:
        first = _standard(_standard(logits[:, 2]) - 0.8 * costs[:, 2])
    return first, np.column_stack(fields)


def _visual_fields(
    views: list[np.ndarray],
    weights: np.ndarray,
    ratings: np.ndarray,
    core: np.ndarray,
    cancelled: Callable[[], bool] | None,
) -> np.ndarray | None:
    """Reproduce the additional 169 columns from evals.selection.visual_edit."""
    n = len(ratings)
    parts = [_standard(ratings.astype(np.float32)) * (0.25 / np.sqrt(2)) * weights[0]]
    for view, block, scale in zip(
        views, np.split(weights[1:], 3), (1, 0.5, 1), strict=True
    ):
        if cancelled and cancelled():
            return None
        delta = view - view.mean(axis=0)
        delta /= max(1e-6, np.sqrt(np.mean(np.sum(delta**2, axis=1))))
        parts.append((delta * scale) @ block)

    scores = np.column_stack(parts).sum(axis=1)
    wide, quality = core[:, 0], core[:, 2]
    mixture = (scores + wide) / 2
    scaled = _standard(scores)
    fields = [
        scores,
        scaled,
        _percentiles(scores),
        scores - np.sort(scores)[-max(1, n // 10)],
        *parts,
        _standard(wide) - scaled,
        wide - scores,
    ]
    for values in (scores, wide, mixture):
        p = _softmax(values[None].copy())[0]
        fields.extend([np.log(p + 1e-8), p, np.sqrt(p)])
    chances = np.array(_inclusion(scores.tolist()))[:, None]
    for view in views:
        summary = np.empty((7, n))
        rivals = np.empty((30, n))
        neighbors = np.empty((13, n))
        for start in range(0, n, _BATCH):
            if cancelled and cancelled():
                return None
            b = slice(start, start + _BATCH)
            _, local, other, nearby = _local_features(
                view[b] @ view.T,
                start,
                scores,
                quality,
                chances,
                rivals=True,
                neighborhood=True,
                neighbor_scores=mixture,
            )
            summary[:, b], rivals[:, b], neighbors[:, b] = local, other, nearby
        # Training computed the visual similarities in single precision.
        summary[2] = _standard(summary[1].astype(np.float32))
        summary[3] = _standard(summary[0].astype(np.float32))
        neighbors[-2] = _standard(neighbors[-2])
        fields.extend([*summary[[1, 2, 0, 3, 4, 5, 6]], *rivals, *neighbors])
    return np.column_stack(fields)


class _Estimates(NamedTuple):
    first: np.ndarray | None
    readouts: np.ndarray
    fields: np.ndarray


def _estimates(
    model: _Model,
    vectors: list[np.ndarray],
    ratings: np.ndarray,
    people: np.ndarray,
    cancelled: Callable[[], bool] | None,
    qwen: list[np.ndarray] | None,
) -> _Estimates | None:
    features = _features(model, vectors, ratings, people, cancelled)
    if features is None:
        return None
    first, core = features
    if qwen is not None:
        extra = _visual_fields(qwen, model.visual, ratings, core, cancelled)
        if extra is None:
            return None
        core = np.column_stack((core, extra))
    readouts = core @ model.readout
    if not np.isfinite(readouts).all():
        raise ValueError("Invalid travel editor estimate.")
    return _Estimates(first, readouts, core)


def _combine(result: _Estimates) -> np.ndarray:
    if result.first is None:
        raise ValueError("Missing initial travel editor estimate.")
    if result.readouts.ndim == 1:
        scores = (result.first + _standard(result.readouts)) / 2
    else:
        absolute, relative = map(_standard, result.readouts.T)
        scores = 0.25 * result.first + 0.375 * (absolute + relative)
    if not np.isfinite(scores).all():
        raise ValueError("Invalid travel editor score.")
    return scores


def _scores(
    vectors: list[np.ndarray],
    ratings: np.ndarray,
    people: np.ndarray,
    cancelled: Callable[[], bool] | None,
    qwen: list[np.ndarray] | None = None,
) -> np.ndarray | None:
    model = _model(visual=qwen is not None)
    result = _estimates(model, vectors, ratings, people, cancelled, qwen)
    return None if result is None else _combine(result)


def priorities(
    keys: list[str],
    assessments: Mapping[str, siglip.Assessment],
    scenes: Mapping[str, apple.Scene],
    cancelled: Callable[[], bool] | None,
    alternatives: dict[str, str] | None,
    qwen: Mapping[str, qwen_vision.Assessment] | None = None,
    scene_features: Mapping[str, scene_models.Assessment] | None = None,
    opening: opening_ensemble.Opening | None = None,
) -> dict[str, float]:
    """Rank from cached features alone. The caller supplies sorted, unique IDs."""
    n = len(keys)
    if opening is not None and scene_features is None:
        raise ValueError("The joint opening requires scene coverage.")
    if scene_features is not None and (
        qwen is None or scene_features.keys() != scenes.keys()
    ):
        raise ValueError("Scene coverage requires every visual assessment.")
    vectors = [np.empty((n, width)) for width in _WIDTHS[1:5]]
    views = (
        [np.empty((n, 2048), np.float32) for _ in range(3)]
        if qwen is not None
        else None
    )
    for i, key in enumerate(keys):
        if cancelled and cancelled():
            return {}
        features = (*assessments[key].vectors(), scenes[key].vector())
        for view, feature in zip(vectors, features, strict=True):
            view[i] = feature
        if qwen is not None:
            for view, feature in zip(views, qwen[key].vectors(), strict=True):
                view[i] = feature
    if n == 1:
        return {keys[0]: 1.0}
    ratings = np.array([assessments[k].score for k in keys])
    people = np.array([scenes[k].people for k in keys])
    baseline = _estimates(
        _model(visual=views is not None), vectors, ratings, people, cancelled, views
    )
    if baseline is None:
        return {}
    scores = _combine(baseline)
    visual, _, _, vision = vectors
    limit = (15 * n) // 100 if views is not None else 0
    if scene_features is not None:
        limit = max(1, limit)
    # The scene model only needs the original opening. It will attach
    # burst annotations to the final order after choosing the rest.
    links = None
    if scene_features is None and alternatives is not None:
        links = {} if limit >= 2 else alternatives
    ranked = _rank(
        keys,
        scenes,
        scores.tolist(),
        lambda i: (visual @ visual[i]).tolist(),
        lambda i: (vision @ vision[i]).tolist(),
        0.4,
        cancelled,
        links,
        power=1.5,
        stop_after=limit if scene_features is not None else None,
    )
    if not ranked or (limit < 2 and scene_features is None):
        return ranked
    result = _estimates(_opening_model(), vectors, ratings, people, cancelled, views)
    if result is None:
        return {}
    estimates = np.column_stack([_standard(row) for row in result.readouts.T])
    index = {key: i for i, key in enumerate(keys)}
    original = [index[key] for key in ranked]
    order = refine(original, limit, estimates, visual, vision, cancelled)
    if not order:
        return {}
    if scene_features is not None:
        assert views is not None and baseline.first is not None
        pe = np.empty((n, 1024), np.float32)
        aesthetics = np.empty((n, 768), np.float32)
        for i, key in enumerate(keys):
            if cancelled and cancelled():
                return {}
            pe[i], aesthetics[i] = scene_features[key].vectors()
        weights = coverage.load()
        data = coverage.measure(
            weights,
            result.fields,
            [visual, vision, views[0], views[2], pe, aesthetics],
            cancelled,
        )
        if data is None:
            return {}
        prediction = coverage.predict(weights, baseline.first, data, cancelled)
        if prediction is None:
            return {}
        order = coverage.order(
            order, prediction, data.topics, visual, vision, cancelled
        )
        if not order:
            return {}
        if opening is not None and joint_opening.pool_size(n):
            lead = opening.estimate(keys, order, weights, data, cancelled)
            if lead is None:
                return {}
            order = joint_opening.order(
                order,
                lead,
                0.5 * (prediction + estimates[:, 1]),
                visual,
                vision,
                data.topics,
                cancelled,
            )
            if not order:
                return {}
        if alternatives is not None:
            links = relink(keys, order, vision, scenes, {}, cancelled)
            if links is None:
                return {}
            alternatives.update(links)
    elif alternatives is not None and links:
        if order != original:
            links = relink(keys, order[:limit], vision, scenes, links, cancelled)
            if links is None:
                return {}
        alternatives.update(links)
    return {keys[i]: float(n - j) for j, i in enumerate(order)}
