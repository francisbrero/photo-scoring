"""Fixed 100-photo research ranking. No reference choices enter prediction."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.special import softmax
from scipy.stats import rankdata

from . import contenders as base


def centered(vectors: np.ndarray) -> np.ndarray:
    delta = vectors - vectors.mean(axis=0)
    return delta / max(1e-6, np.sqrt(np.mean(np.sum(delta**2, axis=1))))


def design(quality: np.ndarray, vectors: np.ndarray) -> np.ndarray:
    """Apply the training scales to the rating and three visual summaries."""
    last, middle, spread = np.moveaxis(vectors, 1, 0)
    return np.column_stack(
        [
            base.standard(quality.astype(np.float32)) * (0.25 / np.sqrt(2.0)),
            centered(last),
            0.5 * centered(middle),
            centered(spread),
        ]
    ).astype(np.float32)


def project(x: np.ndarray, weights: np.ndarray) -> np.ndarray:
    cuts = [1, 2049, 4097]
    return np.column_stack(
        [
            block @ w
            for block, w in zip(
                np.split(x, cuts, axis=1), np.split(weights, cuts), strict=True
            )
        ]
    )


def context(core: np.ndarray, parts: np.ndarray, vectors: np.ndarray) -> np.ndarray:
    """Describe agreements and visually similar alternatives for a second readout."""
    v = parts.sum(axis=1)
    quality = core[:, 2]
    wide = core[:, 0]
    mixture = (v + wide) / 2
    standardized = base.standard(v)
    features = [
        v,
        standardized,
        rankdata(v),
        v - np.sort(v)[-10],
        *parts.T,
        base.standard(wide) - standardized,
        wide - v,
    ]
    for score in (v, wide, mixture):
        p = softmax(score)
        features.extend([np.log(p + 1e-8), p, np.sqrt(p)])
    chance = base._chances(v)
    for view in np.moveaxis(vectors, 1, 0):
        sim = view @ view.T
        best = np.sort(base._other(sim), axis=1)
        mean = sim.mean(axis=1)
        features.extend(
            [
                mean,
                base.standard(mean),
                best[:, -1],
                base.standard(best[:, -1]),
                best[:, -1] - best[:, -2],
                best[:, -5],
                best[:, -15],
            ]
        )
        features.extend(base._rivals(sim, v, quality, chance))
        features.extend(base._neighborhood(sim, mixture))
    return np.column_stack([core, *features])


@dataclass
class VisualEdit:
    """Only numeric projections are retained in a fitted model."""

    original: np.ndarray
    wide: np.ndarray
    visual: np.ndarray
    linear: np.ndarray
    basis: np.ndarray
    signs: np.ndarray
    calibration: np.ndarray

    def scores(self, album: base.Album, vectors: np.ndarray) -> np.ndarray:
        hidden = album.directions() @ self.basis.T
        logits = album.design @ self.linear + (hidden**2) @ self.signs
        first = base.standard(
            0.8 * album.adjusted(logits) + 0.2 * base.standard(logits)
        )
        parts = project(design(album.quality, vectors), self.visual)
        core = album.context(self.wide, self.original)
        readouts = context(core, parts, vectors) @ self.calibration
        absolute, relative = map(base.standard, readouts.T)
        return 0.25 * first + 0.375 * (absolute + relative)

    def order(self, album: base.Album, vectors: np.ndarray) -> list[str]:
        return album.rank(self.scores(album, vectors), 0.4)

    def save(self, path: Path) -> None:
        with path.open("xb") as file:
            np.savez(file, **vars(self))

    @classmethod
    def load(cls, path: Path) -> "VisualEdit":
        with np.load(path, allow_pickle=False) as data:
            return cls(**data)
