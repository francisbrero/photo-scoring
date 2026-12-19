"""Score the fixed 100-frame travel benchmark using cached features only."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.special import expit, softmax
from scipy.stats import rankdata

from photo_score.triage.editor import _inclusion, _rank

from .fit_expansion import SCALES, features

_SIZE = 100
_CUTS = np.cumsum([v[0] for v in SCALES.values()])[:-1]
_COMPONENTS = 128


def standard(values: np.ndarray) -> np.ndarray:
    return (values - values.mean()) / max(1e-8, values.std())


def unit(values: np.ndarray) -> np.ndarray:
    return values / np.maximum(1e-8, np.linalg.norm(values, axis=1, keepdims=True))


def _chances(logits: np.ndarray) -> np.ndarray:
    return np.array(_inclusion(logits.tolist()))


def _other(similarity: np.ndarray) -> np.ndarray:
    row = similarity.copy()
    np.fill_diagonal(row, -np.inf)
    return row


def _competition(
    similarity: np.ndarray, chance: np.ndarray, threshold: float
) -> np.ndarray:
    penalty = np.maximum(0, (similarity - threshold) / (1 - threshold))
    return np.sqrt((penalty**2) @ chance)


def _rivals(
    similarity: np.ndarray, logits: np.ndarray, quality: np.ndarray, chance: np.ndarray
) -> list[np.ndarray]:
    """Describe alternatives at different levels of visual similarity."""
    s = _other(similarity)
    delta = logits[None, :] - logits[:, None]
    result = []
    for temperature in (0.015, 0.05, 0.15):
        plain = softmax(s / temperature, axis=1)
        strong = softmax(s / temperature + logits, axis=1)
        result.extend(
            [
                plain @ logits,
                plain @ quality,
                strong @ logits,
                strong @ quality,
                np.linalg.norm(strong, axis=1),
                np.log1p(np.exp((s - 0.85) / temperature + delta).sum(axis=1)),
            ]
        )
    for threshold in (0.55, 0.70, 0.80, 0.90):
        near = np.maximum(0, (s - threshold) / (1 - threshold))
        result.extend(
            [
                _competition(s, chance, threshold),
                np.log1p((near > 0).sum(axis=1)),
                (near * expit(delta / 0.5)).max(axis=1),
            ]
        )
    return result


def _neighborhood(sim: np.ndarray, logits: np.ndarray) -> list[np.ndarray]:
    s = _other(sim)
    delta = logits[None, :] - logits[:, None]
    result = []
    for temperature in (0.04, 0.15):
        weight = softmax(s / temperature + logits, axis=1)
        similarity = (weight * sim).sum(axis=1)
        best = logits[weight.argmax(axis=1)]
        result.extend(
            [
                similarity,
                best,
                best - logits,
                (sim.sum(axis=1) - sim.diagonal()) / len(s) - similarity,
                np.linalg.norm(weight, axis=1),
            ]
        )
    near = np.maximum(s - 0.70, 0) / 0.30
    result.extend(
        [
            (near**1.5 * expit(delta / 0.5)).max(axis=1),
            standard(np.log1p((near**2).sum(axis=1))),
            np.log1p(np.exp((s - 0.80) / 0.03 + delta).sum(axis=1)),
        ]
    )
    return result


@dataclass
class Album:
    ids: list[str]
    design: np.ndarray
    similarities: list[np.ndarray]
    quality: np.ndarray
    people: np.ndarray

    @classmethod
    def from_cache(cls, assessments: dict, scenes: dict) -> "Album":
        """Only for the fixed study. No labels or paths are needed to rank."""
        ids = sorted(assessments)
        if len(ids) != _SIZE or set(ids) != scenes.keys():
            raise ValueError("The study requires 100 complete feature pairs.")
        ordered = {k: assessments[k] for k in ids}
        x, pooled, early, late, vision = features(ordered, scenes)
        return cls(
            ids,
            x,
            [a @ a.T for a in (vision, pooled, late, early)],
            np.array([a.score for a in ordered.values()]),
            np.array([scenes[k].people for k in ids]),
        )

    def directions(self) -> np.ndarray:
        # Keep each centered view equally long, including very typical images.
        pooled, early, late, vision = np.split(self.design, _CUTS, axis=1)[1:5]
        return 0.5 * np.column_stack([unit(a) for a in (pooled, vision, late, early)])

    def adjusted(self, logits: np.ndarray) -> np.ndarray:
        chances = _chances(logits)
        return standard(logits) - 0.25 * sum(
            _competition(_other(s), chances, 0.70) for s in self.similarities[:2]
        )

    def context(self, wide: np.ndarray, original: np.ndarray) -> np.ndarray:
        """Fit on out-of-fold predictions. No edits are accessible at inference."""
        blocks = np.split(self.design, _CUTS, axis=1)
        first = [x @ w for x, w in zip(blocks, np.split(wide, _CUTS), strict=True)]
        second = [x @ w for x, w in zip(blocks, np.split(original, _CUTS), strict=True)]
        v, old = sum(first), sum(second)
        quality = standard(self.quality)
        chance = _chances(v)
        vision, pooled, late, early = self.similarities
        sims = [vision, pooled, late, early, (vision + pooled) * 0.5]
        values = [
            v,
            standard(v),
            quality,
            *[_competition(_other(s), chance, 0.70) for s in sims[:2]],
            self.quality,
            self.people,
            rankdata(v),
            v - np.sort(v)[-10],
            *first[1:],
        ]
        for k, s in zip((4, 1, 3, 2), self.similarities, strict=True):
            scale = tuple(SCALES.values())[k][1] / np.sqrt(2.0)
            values.extend([np.linalg.norm(blocks[k], axis=1) / scale, s.mean(axis=1)])
        for s in sims:
            sorted_s = np.sort(_other(s), axis=1)
            nearest = sorted_s[:, -1]
            mean = s.mean(axis=1)
            values.extend(
                [
                    nearest,
                    mean,
                    standard(mean),
                    standard(nearest),
                    nearest - sorted_s[:, -2],
                    sorted_s[:, -5],
                    sorted_s[:, -15],
                ]
            )
        for i in (0, 1, 4):
            values.extend(_rivals(sims[i], v, quality, chance))
        values.extend(
            [
                standard(v) - standard(old),
                old,
                standard(old),
                quality,
                self.adjusted(old),
                self.adjusted(v),
                *second[1:],
            ]
        )
        for s in self.similarities:
            values.extend(_neighborhood(s, v))
        return np.column_stack(values)

    def rank(self, scores: np.ndarray, coverage: float) -> list[str]:
        if not np.isfinite(scores).all():
            raise ValueError("Non-finite score.")
        scene, visual = self.similarities[:2]
        # With no alternative annotations, the ranker reads just similarity rows.
        return list(
            _rank(
                self.ids,
                {},
                scores.tolist(),
                visual.__getitem__,
                scene.__getitem__,
                coverage,
                None,
                None,
                power=1.5,
            )
        )


@dataclass
class Model:
    original: np.ndarray
    wide: np.ndarray
    linear: np.ndarray
    basis: np.ndarray
    signs: np.ndarray
    calibration: np.ndarray

    def order(self, album: Album) -> list[str]:
        hidden = album.directions() @ self.basis.T
        logits = album.design @ self.linear + (hidden**2) @ self.signs
        first = standard(0.8 * album.adjusted(logits) + 0.2 * standard(logits))
        second = standard(album.context(self.wide, self.original) @ self.calibration)
        return album.rank((first + second) / 2, 0.4)

    def baseline(self, album: Album) -> list[str]:
        """Use the 0.6.1 recipe trained on the same folds."""
        return album.rank(standard(album.adjusted(album.design @ self.original)), 0.5)

    def save(self, path: Path) -> None:
        with path.open("xb") as file:
            np.savez(file, **vars(self))

    @classmethod
    def load(cls, path: Path) -> "Model":
        with np.load(path, allow_pickle=False) as data:
            return cls(**dict(data))
