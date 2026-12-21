"""Balanced placement and attention measurements for the experiment in GAZE.md."""

import hashlib

import numpy as np


def layouts(ids: list[str], cells: int) -> np.ndarray:
    """Return one page per photo, with zero-based photo numbers in reading order."""
    if (
        len(ids) != 100
        or len(set(ids)) != 100
        or not all(isinstance(s, str) and s for s in ids)
    ):
        raise ValueError("Expected 100 distinct photo identifiers.")
    if type(cells) is not int or cells not in (1, 4, 20):
        raise ValueError("Use 1, 4 or 20 photographs per page.")

    def sort_key(prefix, j):
        return hashlib.sha256(f"gaze-v1/{cells}/{prefix}/{ids[j]}".encode()).digest()

    order = sorted(range(len(ids)), key=lambda j: sort_key("groups", j))
    pages = len(ids) // cells
    rounds = np.empty((cells, pages, cells), dtype=int)
    for r in range(cells):
        for g in range(cells):
            group = order[g * pages : (g + 1) * pages]
            rounds[r, :, (g + r) % cells] = sorted(
                group, key=lambda j: sort_key(f"{r}/{g}", j)
            )
    return rounds.reshape(len(ids), cells)


def measure(
    log_density: np.ndarray, masks: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Return location share and normalized 8 by 8 weights within each cell.

    Masks describe the exact image rectangle of each thumbnail and exclude
    the borders. Exclude padding between the row of cells and the page edge.
    """
    if masks.ndim != 3 or masks.dtype != np.bool_ or log_density.ndim != 2:
        raise ValueError("Expected a density page and one boolean mask per cell.")
    n, h, w = masks.shape
    if n not in (1, 4, 20) or h != 320 // {1: 1, 4: 2, 20: 4}[n] or h != w:
        raise ValueError("Unexpected cell geometry.")
    rows = 320 // h
    cols = n // rows
    if log_density.shape != (320, 416 if n == 20 else 320):
        raise ValueError("Unexpected page geometry.")
    gap = (log_density.shape[1] - cols * w) // 2
    field = log_density[:, gap : gap + cols * w].astype(np.float64)
    if not np.all(np.isfinite(field)) or field.max() - field.min() > 650:
        raise ValueError("Invalid attention values.")
    field = np.exp(field - field.max())
    blocks = field.reshape(rows, h, cols, w).transpose(0, 2, 1, 3).reshape(n, h, w)
    total = blocks.sum((1, 2))
    photo = np.sum(blocks, where=masks, axis=(1, 2))
    if (photo <= 0).any():
        raise ValueError("Each image must occupy part of its cell.")
    shares = np.stack([total / total.sum(), photo / total], axis=-1)
    grid = blocks.reshape(n, 8, h // 8, 8, w // 8).sum((2, 4)) / total[:, None, None]
    return shares, grid


def shape_features(grid: np.ndarray) -> np.ndarray:
    """Summarize attention in a single cell, or in a batch of cells."""
    if (
        grid.shape[-2:] != (8, 8)
        or not np.isfinite(grid).all()
        or grid.min() < 0
        or not np.allclose(grid.sum((-2, -1)), 1.0, atol=1.0e-6, rtol=0.0)
    ):
        raise ValueError("Expected a normalized 8 by 8 map.")
    p = grid.astype(np.float64)

    def weighted(x):
        return (p * x).sum((-2, -1))

    pos = (np.arange(8) + 0.5) / 8
    x, y = np.meshgrid(pos, pos)
    stats = [-weighted(np.log(np.maximum(p, 1.0e-300))), weighted(p)]
    for axis in (x, y):
        center = weighted(axis)
        stats.extend((center, np.sqrt(weighted((axis - center[..., None, None]) ** 2))))
    center = p[..., 2:-2, 2:-2].sum((-2, -1))
    edge = 1 - p[..., 1:-1, 1:-1].sum((-2, -1))
    return np.concatenate(
        [p.reshape(*p.shape[:-2], 64), np.stack([*stats, center, edge], axis=-1)],
        axis=-1,
    )


def relative_features(shares: np.ndarray) -> np.ndarray:
    """Compare page share and photo content with all photos at that position.

    Input is indexed by photo then cell. Each photograph appears once in
    each cell. The first column of the result is the mean log page share.
    """
    if (
        shares.shape not in ((100, 4, 2), (100, 20, 2))
        or not np.isfinite(shares).all()
        or shares.min() <= 0
        or shares.max() > 1 + 1.0e-7
    ):
        raise ValueError("Invalid balanced attention shares.")
    area, content = shares.astype(np.float64).transpose(2, 0, 1)
    absolute = np.stack((np.log(area), np.log(content), np.log(area * content)), axis=2)
    relative = absolute - absolute.mean(axis=0, keepdims=True)
    data = np.concatenate((absolute, relative), axis=2)
    return np.concatenate((data.mean(1), data.std(1), data.min(1), data.max(1)), axis=1)
