"""Verify matching details between two previews for the LANDMARKS.md experiment.

Only locate() needs OpenCV. Neither the app nor the frozen replay needs it.
"""

from typing import NamedTuple

import numpy as np
from PIL import Image, ImageOps


class Features(NamedTuple):
    points: np.ndarray
    cells: np.ndarray
    descriptors: np.ndarray


class Match(NamedTuple):
    left: np.ndarray
    right: np.ndarray
    aligned: np.ndarray
    transform: complex = 0j
    offset: complex = 0j
    error: float = 0.0


def locate(image: Image.Image) -> Features:
    import cv2

    preview = ImageOps.exif_transpose(image).convert("L")
    preview.thumbnail((384, 384), Image.Resampling.LANCZOS)
    points, values = cv2.SIFT_create(nfeatures=200).detectAndCompute(
        np.asarray(preview), None
    )
    seen = set()
    ids = []
    for i in sorted(range(len(points)), key=lambda j: -points[j].response):
        pixel = tuple(round(v) for v in points[i].pt)
        if pixel not in seen:
            seen.add(pixel)
            ids.append(i)
        if len(ids) == 144:
            break

    if not ids:
        return Features(np.empty(0, complex), np.empty(0, int), np.empty((0, 128)))

    xy = np.array([points[i].pt for i in ids])
    grid = (xy * 4 / preview.size).astype(int).clip(0, 3)
    z = (xy[:, 0] + 1j * xy[:, 1]) / max(preview.size)
    descriptors = np.array(values[ids], dtype=np.float64)
    descriptors /= descriptors.sum(axis=1, keepdims=True).clip(min=1)
    return Features(z, grid[:, 0] + 4 * grid[:, 1], np.sqrt(descriptors))


def neighbors(left: np.ndarray, right: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Two-way nearest matches with a strict distance ratio on both sides."""
    if min(len(left), len(right)) < 2:
        return np.empty(0, int), np.empty(0, int)

    # Squared Euclidean distance. Avoid a 144 x 144 x 128 temporary.
    d = left @ right.T
    d *= -2
    d += np.einsum("ij,ij->i", left, left)[:, None]
    d += np.einsum("ij,ij->i", right, right)
    np.maximum(d, 0, out=d)
    row = np.arange(len(left))
    col = d.argmin(axis=1)
    best = d[row, col]
    d[row, col] = np.inf
    forward = best < 0.8**2 * d.min(axis=1)
    d[row, col] = best
    row, col = row[forward], col[forward]
    if not len(row):
        return row, col

    # Only the closest left point can pass, even if several want the same right.
    chosen = row == d.argmin(axis=0)[col]
    row, col = row[chosen], col[chosen]
    d[row, col] = np.inf
    reverse = best[row] < 0.8**2 * d.min(axis=0)[col]
    return row[reverse], col[reverse]


def align(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, complex, complex, float]:
    """Estimate y = a*x + b from pairs of matched points in complex coordinates."""
    best = np.empty(0, int), 0j, 0j, 0.0
    if len(x) < 4:
        return best
    i, j = np.triu_indices(len(x), k=1)
    dx, dy = x[j] - x[i], y[j] - y[i]
    wide = (abs(dx) >= 0.04) & (abs(dy) >= 0.04)
    a = dy[wide] / dx[wide]
    b = y[i[wide]] - a * x[i[wide]]
    scale = abs(a)
    keep = (scale >= 0.4) & (scale <= 2.5)
    candidates = np.flatnonzero(keep)
    for start in range(0, len(candidates), 512):
        k = candidates[start : start + 512]
        diff = a[k, None] * x + b[k, None] - y
        squared = abs(diff) ** 2 / scale[k, None]
        good = squared <= 0.015**2
        n = good.sum(axis=1)
        if n.max() < max(4, len(best[0])):
            continue
        winners = np.flatnonzero(n == n.max())
        errors = (squared[winners] * good[winners]).sum(axis=1) / n[winners]
        first = errors.argmin()
        winner, error = winners[first], float(errors[first])
        if n[winner] > len(best[0]) or error < best[3]:
            p = k[winner]
            best = np.flatnonzero(good[winner]), a[p], b[p], error
    return best


def match(left: Features, right: Features) -> Match:
    i, j = neighbors(left.descriptors, right.descriptors)
    return Match(i, j, *align(left.points[i], right.points[j]))


def strengths(count: np.ndarray, area: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Strength and its spread-weighted alternative. Area is the cell count product."""
    score = -np.expm1(-np.maximum(0, np.asarray(count, float) - 3) / 6)
    return score, score * np.sqrt(np.asarray(area, float)) / 16
