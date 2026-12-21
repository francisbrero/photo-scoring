"""Rank the rest of an album after the short edit, entirely from cached vectors.

The model combines the estimated chance of a pick with learned comparisons
between photos. Descriptions are fixed directions in Perception Encoder space.
No captions, filenames, scores from outside the collection or editor replies
are needed. Only a batch of pairwise comparisons is resident at a time.
"""

from collections.abc import Callable, Iterator
from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np

WEIGHTS = Path(__file__).with_name("_coverage.npz")
_BATCH = 64
# SigLIP, Vision, two Qwen summaries, PE-Core and FGAesQ.
_SCALES = (0.9, 0.45, 1.15, 1.05, 0.94, 0.77)
# Same three groups of estimates as in the fitted short edit.
_COLUMNS = [*range(15), *range(145, 151), *range(212, 224)]
_SHAPES = {
    "perception": (1025,),
    "aesthetics": (769,),
    "linear": (453, 2),
    "concepts": (791, 1024),
    "counts": (24,),
    "temperature": (),
    "mean": (66,),
    "sd": (66,),
}
_NETWORK = {
    "image": (7808, 35),
    "hints": (132, 35),
    "offset": (35,),
    "qkv": (32, 96),
    "center": (4, 4),
    "temperatures": (4,),
    "selfcost": (4,),
    "interest": (32, 4),
    "initial": (4,),
    "gate": (108, 32),
    "bias": (32,),
    "readout": (32, 3),
    "hidden": (32, 3),
    "base": (3,),
}
Weights = dict[str, np.ndarray]
Cancel = Callable[[], bool] | None


@cache
def load(path: Path = WEIGHTS) -> Weights:
    with np.load(path, allow_pickle=False) as data:
        w = dict(data)
    expected = _SHAPES | {key: (3, *shape) for key, shape in _NETWORK.items()}
    if w.keys() != expected.keys() or any(
        w[k].shape != shape or not np.isfinite(w[k]).all()
        for k, shape in expected.items()
    ):
        raise ValueError("Invalid scene coverage weights.")
    sizes = w["counts"]
    if (
        sizes.dtype.kind not in "iu"
        or sizes.min() < 1
        or sizes[:16].sum() != 566
        or sizes.sum() != len(w["concepts"])
        or np.any(w["sd"] <= 0)
        or w["temperature"] <= 0
    ):
        raise ValueError("Invalid scene coverage groups or scales.")
    return w


def standard(x: np.ndarray) -> np.ndarray:
    return (x - x.mean(axis=0)) / np.maximum(x.std(axis=0), 1e-8)


def _softmax(x: np.ndarray) -> np.ndarray:
    exp = np.exp(x - x.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)


def _unit(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-8)


def centered(x: np.ndarray) -> np.ndarray:
    delta = x - x.mean(axis=0)
    return delta / max(1e-8, np.sqrt(np.mean(np.sum(delta**2, axis=1))))


def _blocks(n: int) -> Iterator[slice]:
    for start in range(0, n, _BATCH):
        yield slice(start, min(start + _BATCH, n))


def _round(x: np.ndarray) -> np.ndarray:
    """Retain the same precision as the feature store used by the fit."""
    return x.astype(np.float16).astype(np.float32)


def project(ratings: np.ndarray, visual: np.ndarray, coeff: np.ndarray) -> np.ndarray:
    quality = standard(ratings.astype(np.float32)) * np.float32(0.25 / np.sqrt(2))
    return np.column_stack([quality * coeff[0], centered(visual) @ coeff[1:]])


def _evidence(parts: np.ndarray, wide: np.ndarray) -> np.ndarray:
    score = parts.sum(1)
    prob = _softmax(score)
    threshold = np.sort(score)[-max(1, len(score) // 10)]
    return np.column_stack(
        [
            parts,
            score,
            standard(score),
            wide,
            standard(wide),
            score - threshold,
            np.log(prob + 1e-8),
            np.sqrt(prob),
            prob,
            standard(parts),
        ]
    )


def language(w: Weights, pe: np.ndarray) -> list[np.ndarray]:
    """Describe subjects, locally distinctive subjects, style and broad categories."""
    logits = pe @ w["concepts"].T * float(w["temperature"])
    topic, style = logits[:, :566], logits[:, 566:]
    centered_topic = topic - topic.mean(axis=1, keepdims=True)
    local = centered_topic - 0.75 * centered_topic.mean(axis=0)
    # Average evidence within a category so large categories don't win by size.
    labels = []
    for group in np.split(topic, w["counts"][:15].cumsum(), axis=1):
        peak = group.max(axis=1)
        labels.append(peak + np.log(np.exp(group - peak[:, None]).mean(axis=1)))
    categories = np.column_stack(labels)
    return [
        _unit(np.sqrt(_softmax(x * 0.82))) for x in (topic, local, style, categories)
    ]


def _rivals(sim: np.ndarray, row: slice, score: np.ndarray, scale: float) -> tuple:
    """Compare with the nearest visual alternative and the strongest similar photo."""
    sim[np.arange(len(sim)), np.arange(row.start, row.stop)] -= 2
    delta = score[None, :] - score[row, None]
    near = _softmax(sim / scale)
    high = _softmax(sim / scale + 1.8 * delta)
    other = np.sum(near * delta, axis=1)
    competitor = np.clip(delta + 0.5, 0, 1) * np.clip((sim - 0.3) / 0.7, 0, 1)
    return (
        other,
        np.sum(high * delta, axis=1),
        competitor.max(axis=1),
        other * sim.max(axis=1),
        np.sum(near * sim, axis=1),
        np.sum(high * sim, axis=1),
    )


def linear_fields(
    core: np.ndarray,
    extra: list[np.ndarray],
    topics: list[np.ndarray],
    cancelled: Cancel = None,
) -> np.ndarray | None:
    wide = core[:, 0]
    scores = [standard(wide), standard(core[:, 212])]
    scores.extend(standard(x.sum(axis=1)) for x in extra)
    avg = np.mean(scores, axis=0)
    comparisons = np.empty((len(core), 24))
    for row in _blocks(len(core)):
        if cancelled and cancelled():
            return None
        values = []
        for v, scale in zip(topics, (0.13, 0.12, 0.08, 0.08), strict=True):
            values.extend(_rivals(_round(v[row] @ v.T), row, avg, scale))
        comparisons[row] = np.column_stack(values)
    return np.column_stack(
        [core, *(_evidence(x, wide) for x in extra), comparisons, standard(comparisons)]
    )


def overview(
    core: np.ndarray,
    extra: list[np.ndarray],
    views: list[np.ndarray],
    cancelled: Cancel = None,
) -> np.ndarray | None:
    """Gather quality, strength of the alternatives, and disagreement among models."""
    compact = core[:, _COLUMNS]
    ratings, people = core[:, 5:7].astype(np.float32).T
    fields = [ratings, np.log1p(people), np.minimum(people, 1), compact]
    scores = [standard(compact[:, 1]), standard(core[:, 213])]
    for parts in extra:
        total = parts.sum(axis=1)
        fields.extend([parts, total])
        scores.append(standard(total))
    avg, dev = np.mean(scores, axis=0), np.std(scores, axis=0)
    fields.extend([avg, dev, avg * dev, np.mean(np.array(scores) < 0, axis=0)])
    rivals = np.empty((len(core), 20), np.float32)
    for row in _blocks(len(core)):
        if cancelled and cancelled():
            return None
        columns = []
        delta = avg[None, :] - avg[row, None]
        for v, scale in zip(views[:4], (0.055, 0.041, 0.08, 0.063), strict=True):
            sim = _round(v[row] @ v.T).astype(float)
            sim[np.arange(len(sim)), np.arange(row.start, row.stop)] -= 2
            near = _softmax(sim / scale)
            high = _softmax(sim / scale + 2 * delta)
            stronger = np.clip(delta + 0.5, 0, 1) * np.clip((sim - 0.5) / 0.5, 0, 1)
            columns.extend(
                [
                    sim.max(1),
                    stronger.max(1),
                    np.sum(near * delta, axis=1),
                    high @ dev,
                    np.sum(high * delta, axis=1),
                ]
            )
        rivals[row] = np.column_stack(columns)
    return np.column_stack([*fields, rivals]).astype(np.float32)


def image_fields(views: list[np.ndarray]) -> Iterator[np.ndarray]:
    """Project one descriptor at a time, retaining the two training round trips."""
    first = np.linalg.norm(_SCALES[:4])
    weights = np.array([first, *_SCALES[4:]]) / np.linalg.norm(_SCALES)
    for j, view in enumerate(views):
        # Training stored PE and FGAesQ before centering. The first four
        # descriptors went through the same half-precision step afterwards.
        if j >= 4:
            view = _round(view)
        delta = view - view.mean(axis=0)
        size = float(np.linalg.norm(delta)) / len(view) ** 0.5
        x = delta / max(1e-7, size) + 0.3 * view
        if j < 4:
            x = _round(x * _SCALES[j] / float(first)) * weights[0]
        else:
            x = x * weights[j - 3]
        yield _round(x)


def _gelu(x: np.ndarray) -> np.ndarray:
    return x / (1 + np.exp(np.clip(-1.7 * x, -80, 80)))


def _attention(
    w: Weights, state: np.ndarray, views: list[np.ndarray], cancelled: Cancel
) -> np.ndarray | None:
    raw, hidden = state[:, :3], state[:, 3:]
    active = _gelu(hidden)
    direct = raw + active @ w["hidden"]
    normalized = hidden / np.sqrt(np.mean(hidden**2, axis=1, keepdims=True) + 0.01)
    q, k, v = (normalized @ w["qkv"]).reshape(-1, 3, 4, 8).transpose(1, 2, 0, 3)
    support = active @ w["interest"] + direct[:, 1, None] * w["initial"]
    result = np.empty_like(direct)
    for row in _blocks(len(raw)):
        if cancelled and cancelled():
            return None
        # The four heads are biased toward alternatives in different visual spaces.
        sim = np.stack([_round(u[row] @ u.T) for u in views[:4]], axis=-1)
        prior = ((sim - 1) / np.exp(w["temperatures"])) @ w["center"]
        weights = (q[:, row] @ k.transpose(0, 2, 1)) * np.float32(8**-0.5)
        weights += prior.transpose(2, 0, 1) + support.T[:, None, :]
        m = row.stop - row.start
        weights[:, np.arange(m), np.arange(row.start, row.stop)] -= w["selfcost"][
            :, None
        ]
        attention = _softmax(weights)
        message = (attention @ v).transpose(1, 0, 2).reshape(m, 32)
        quality = (attention @ direct).transpose(1, 0, 2).reshape(m, 12)
        joined = np.column_stack(
            [active[row], message, normalized[row] * message, quality]
        )
        correction = _gelu(joined @ w["gate"] + w["bias"]) @ w["readout"]
        result[row] = w["base"] + direct[row] + correction
    return result


def network(
    w: Weights, hints: np.ndarray, views: list[np.ndarray], cancelled: Cancel = None
) -> np.ndarray | None:
    """Combine the three independent fits. Outputs represent five, ten and thirty picks."""
    values = np.column_stack(
        [np.clip((hints - w["mean"]) / w["sd"], -4, 4), np.clip(standard(hints), -4, 4)]
    ).astype(np.float32)
    state = np.zeros((3, len(values), 35), dtype=np.float32)
    start = 0
    for part in image_fields(views):
        if cancelled and cancelled():
            return None
        end = start + part.shape[1]
        state += part @ w["image"][:, start:end]
        start = end
    state += values @ w["hints"]
    state += w["offset"][:, None, :]
    votes = []
    for i, current in enumerate(state):
        estimate = _attention(
            {key: w[key][i] for key in _NETWORK}, current, views, cancelled
        )
        if estimate is None:
            return None
        votes.append(standard(estimate))
    return standard(np.mean(votes, axis=0).mean(axis=1))


class Measurements(NamedTuple):
    """Album inputs shared by coverage and the optional five-photo edit."""

    views: list[np.ndarray]
    topics: np.ndarray
    fields: np.ndarray
    hints: np.ndarray


def measure(
    w: Weights,
    core: np.ndarray,
    views: list[np.ndarray],
    cancelled: Cancel = None,
) -> Measurements | None:
    views = [_unit(v.astype(np.float32, copy=False)) for v in views]
    pe, aesthetic = views[-2:]
    ratings = core[:, 5]
    extra = [
        project(ratings, pe, w["perception"]),
        project(ratings, aesthetic, w["aesthetics"]),
    ]
    topics = language(w, pe)
    fields = linear_fields(core, extra, topics, cancelled)
    if fields is None:
        return None
    hints = overview(core, extra, views, cancelled)
    if hints is None:
        return None
    return Measurements(views, topics[1], fields, hints)


def predict(
    w: Weights, first: np.ndarray, data: Measurements, cancelled: Cancel = None
) -> np.ndarray | None:
    absolute = 0.25 * first + 0.75 * standard(data.fields @ w["linear"]).mean(axis=1)
    relative = network(w, data.hints, data.views, cancelled)
    if relative is None:
        return None
    result = 0.5 * (absolute + relative)
    if not np.isfinite(result).all():
        raise ValueError("Invalid scene coverage estimate.")
    return result


def evaluate(
    w: Weights,
    first: np.ndarray,
    core: np.ndarray,
    views: list[np.ndarray],
    cancelled: Cancel = None,
) -> tuple[np.ndarray, np.ndarray] | None:
    data = measure(w, core, views, cancelled)
    if data is None:
        return None
    scores = predict(w, first, data, cancelled)
    return None if scores is None else (scores, data.topics)


def order(
    prefix: list[int],
    estimates: np.ndarray,
    topics: np.ndarray,
    pooled: np.ndarray,
    vision: np.ndarray,
    cancelled: Cancel = None,
) -> list[int]:
    """Keep the original opening and penalize repeated subjects as the edit grows."""
    n = len(estimates)
    chosen = []
    covered, closest = np.zeros((2, n))
    used = np.zeros(n, dtype=bool)
    for i in range(n):
        if cancelled and cancelled():
            return []
        if i < len(prefix):
            pick = prefix[i]
        else:
            strength = 6 * min(1.0, (0.05 * n / (i + 1)) ** 2)
            score = estimates - 0.25 * covered ** (2 / 3)
            score -= strength * np.clip((closest - 0.86) / 0.10, 0, 1)
            score[used] = -np.inf
            pick = int(np.argmax(score))
        chosen.append(pick)
        used[pick] = True
        similarity = vision @ vision[pick]
        joint = 0.5 * (pooled @ pooled[pick] + similarity)
        subject = _round(topics @ topics[pick])
        covered += 0.8 * np.maximum((joint - 0.70) / 0.30, 0) ** 1.5
        covered += 0.2 * np.clip((subject - 0.60) / 0.4, 0, 1) ** 1.5
        closest = np.maximum(closest, similarity)
    return chosen
