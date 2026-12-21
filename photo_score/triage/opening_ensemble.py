"""Median of nine album rankings for the optional joint opening.

Only this estimate and its supporting measurements are new. Scene coverage
still decides which 30 photos and which later positions are eligible.
"""

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from photo_score.inference.errors import ModelNotAvailableError

from . import coverage, opening_network, stage_affinity
from .coverage import Cancel, Weights

# Each entry indexes three seeds in training order, even where the architecture
# is unchanged and only the training objective or training votes are different.
FAMILIES = (
    ("release",),
    ("both", "four", "sheet"),
    ("mean",),
    ("album", "five", "ten", "joint", "both"),
    ("low", "high", "similar", "equal"),
    ("reason", "strength", "both", "experts", "extra"),
    ("own", "whole", "local", "incoming"),
    ("trip", "leaders", "near", "strong"),
    ("channel", "direction", "local", "neighbor"),
)
_SEEDS = 3
_ADDITIONAL = (sum(map(len, FAMILIES)) - 1) * _SEEDS
_EXTRA = {
    "why": (6, 32, 8),
    "why_offset": (6, 8),
    "routes": (6, 32, 15),
    "route_offset": (6, 15),
    "comparison": (12, 64, 32),
    "context": (12, 64, 64),
}
# Keep the size of every photo-by-photo attention matrix bounded.
_MAX_IMAGES = 512
WEIGHTS = Path(__file__).with_name("_joint.npz")
SHA256 = "cd83b2278113e9d276c8b9cfae18c39af4428d4bff747a3807af16eb55f6a49e"


def check(w: Weights) -> None:
    expected = {
        name: ((_ADDITIONAL, *shape), np.float32)
        for name, shape in coverage._NETWORK.items()
    }
    for key, shape in _EXTRA.items():
        expected[key] = (shape, np.float32)
    expected["base_linear"] = ((453,), np.float64)
    expected["stage_linear"] = ((708, 3), np.float64)
    if "steps" in w:
        expected["image"] = (expected["image"][0], np.int16)
        expected["steps"] = ((_ADDITIONAL, 35), np.float32)
    if (
        w.keys() != expected.keys()
        or any(
            w[k].shape != shape or w[k].dtype != dtype or not np.isfinite(w[k]).all()
            for k, (shape, dtype) in expected.items()
        )
        or ("steps" in w and (w["steps"] < 0).any())
    ):
        raise ValueError("Invalid joint opening weights.")


@lru_cache(maxsize=1)
def load(path: Path) -> Weights:
    if path == WEIGHTS:
        try:
            with path.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != SHA256:
                    raise ValueError("Invalid joint opening weights.")
        except (OSError, ValueError) as exc:
            raise ModelNotAvailableError(
                "The installed Five together model is missing or damaged. "
                "Reinstall Photo Scorer or choose Scene coverage."
            ) from exc
    with np.load(path, allow_pickle=False) as archive:
        w = dict(archive)
    check(w)
    return w


def _fit(
    w: Weights, seed: int, index: int, reference: Weights, extra: dict[str, int]
) -> Weights:
    if index < 0:
        return {k: reference[k][seed] for k in coverage._NETWORK}
    result = {k: w[k][index] for k in coverage._NETWORK}
    if "steps" in w:
        delta = result["image"] * w["steps"][index]
        result["image"] = reference["image"][seed] + delta
    for name, i in extra.items():
        result[name] = w[name][i + seed]
    return result


def _standard(x: np.ndarray) -> np.ndarray:
    return (x - x.mean(axis=0)) / np.maximum(x.std(axis=0), 1e-7)


def _votes(
    w: Weights,
    reference: Weights,
    images: np.ndarray,
    sims: np.ndarray,
    hints: np.ndarray,
    cancelled: Cancel,
) -> Iterator[np.ndarray]:
    """Supply one standardized five-choice estimate per family."""
    at = -_SEEDS
    for group, variants in enumerate(FAMILIES):
        estimates = []
        for i, name in enumerate(variants):
            if cancelled and cancelled():
                return
            extra = {}
            method = "release"
            transformed = images
            if group == 5 and name in ("experts", "extra"):
                method = name
                extra = {
                    key: (i - 3) * _SEEDS
                    for key in ("why", "why_offset", "routes", "route_offset")
                }
            elif group == 6:
                method = name
                extra = {"comparison": i * _SEEDS}
            elif group == 7:
                method = name
                extra = {"context": i * _SEEDS}
            elif group == 8:
                transformed = opening_network.transform(images, sims, name).astype(
                    np.float32
                )
            votes = []
            for j in range(_SEEDS):
                if cancelled and cancelled():
                    return
                fit = _fit(w, j, at + j, reference, extra)
                scores = opening_network.scores(fit, transformed, sims, hints, method)
                votes.append(_standard(scores[:, 0].astype(float)))
            at += _SEEDS
            estimates.append(_standard(np.mean(votes, axis=0)))
        yield _standard(np.mean(estimates, axis=0))


def median(votes: np.ndarray) -> np.ndarray:
    """Assign the release scores to the median ordering with averaged ties."""
    if (
        votes.ndim != 2
        or len(votes) != len(FAMILIES)
        or not votes.shape[1]
        or not np.isfinite(votes).all()
    ):
        raise ValueError("Expected finite scores for each of the nine families.")

    def bounds(values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        ordered = np.sort(values)
        return np.searchsorted(ordered, values), np.searchsorted(
            ordered, values, side="right"
        )

    # Twice the midrank minus one is monotonic, so no fractional ranks are needed.
    middle = np.median([sum(bounds(-row)) for row in votes], axis=0)
    left, right = bounds(middle)
    sums = np.r_[0.0, np.cumsum(np.sort(votes[0])[::-1], dtype=float)]
    assigned = (sums[right] - sums[left]) / (right - left)
    return _standard(assigned)


def families(
    w: Weights,
    reference: Weights,
    images: np.ndarray,
    sims: np.ndarray,
    hints: np.ndarray,
    cancelled: Cancel = None,
) -> np.ndarray | None:
    """Run all fits on the same rounded features as the original study."""
    values = np.column_stack(
        [(hints - reference["mean"]) / reference["sd"], _standard(hints)]
    )
    values = np.clip(values, -4, 4).astype(np.float32)
    rows = list(
        _votes(
            w,
            reference,
            images.astype(np.float32, copy=False),
            sims.astype(np.float32, copy=False),
            values,
            cancelled,
        )
    )
    if len(rows) != len(FAMILIES):
        return None
    return np.stack(rows)


def merit(
    w: Weights, votes: np.ndarray, fields: np.ndarray, stages: np.ndarray
) -> np.ndarray:
    """Weight the median order by 1/2 and each linear component by 1/4."""
    five = _standard(fields @ w["base_linear"])
    combined = np.column_stack([fields.astype(np.float32), stages]).astype(float)
    whole = _standard(combined @ w["stage_linear"])
    deep = _standard(whole.mean(axis=1))
    return 0.5 * median(votes) + 0.25 * (five + deep)


def sample(order: list[int]) -> np.ndarray:
    """Include the first 30 and take equally spaced positions in the tail.

    The original ranking and measurements still see all photographs. The
    extra network comparisons and layer statistics use at most 512 photos.
    """
    if len(order) <= _MAX_IMAGES:
        return np.arange(len(order))
    count = _MAX_IMAGES - 30
    indices = 30 + (2 * np.arange(count) + 1) * (len(order) - 30) // (2 * count)
    return np.sort(np.concatenate([order[:30], np.asarray(order)[indices]]))


@dataclass(frozen=True)
class Opening:
    """Additional parameters and per-image measurements for the joint edit."""

    weights: Weights
    stages: stage_affinity.Source

    def estimate(
        self,
        keys: list[str],
        original: list[int],
        reference: Weights,
        data: coverage.Measurements,
        cancelled: Cancel = None,
    ) -> np.ndarray | None:
        """Score every eligible photo in the context of a bounded album sample."""
        if cancelled and cancelled():
            return None
        indices = sample(original)
        stages = stage_affinity.from_cache(
            [keys[i] for i in indices], self.stages, cancelled
        )
        if stages is None:
            return None
        views = (
            [x[indices] for x in data.views] if len(indices) < len(keys) else data.views
        )
        images = np.column_stack(list(coverage.image_fields(views)))
        similarities = np.stack([coverage._round(v @ v.T) for v in views[:4]])
        votes = families(
            self.weights,
            reference,
            images,
            similarities,
            data.hints[indices],
            cancelled,
        )
        if votes is None:
            return None
        # The search uses only the first 30 eligible indices. Make accidental
        # use of an unsampled score detectable by its finite-value check.
        scores = np.full(len(keys), np.nan)
        scores[indices] = merit(self.weights, votes, data.fields[indices], stages)
        return scores
