"""Measure organization of edges in a travel photograph at two viewing sizes."""

import numpy as np
from PIL import Image

LARGE = (384, 384)
SMALL = (196, 166)
_PROFILE = (
    "edge_strength",
    "coherence",
    "axis_aligned",
    "diagonal",
    "parallel",
    "local_contrast",
    "focus_concentration",
)
_VIEW = _PROFILE + (
    "vertical_midline",
    "vertical_mirror",
    "horizontal_midline",
    "horizontal_mirror",
    "repeat_x",
    "repeat_y",
    "repeat_oblique",
    "repeat_twice",
    "lead_peak",
    "convergence_peak",
    "convergence_prominence",
    "lead_at_focus",
    "convergence_at_focus",
)
_MAPS = ("edges", "focus", "lead", "convergence")
COLUMNS = {
    "large": _VIEW,
    "small": _VIEW,
    "survival": tuple(f"min_{k}" for k in _VIEW)
    + tuple(f"delta_{k}" for k in _VIEW)
    + tuple(f"agreement_{k}" for k in _MAPS),
    "shuffled": _VIEW,
    "excess": _VIEW,
}
GROUPS = tuple(COLUMNS)

# Each descriptor occupies one sixteenth of each dimension. Shuffling *after*
# extraction keeps local structure and introduces no artificial edge pixels.
_SHUFFLE = np.random.default_rng(20261221).permutation(256)
_ROW, _COL = np.indices((16, 16))
_AXES = (_ROW + _COL).ravel()
_BOX = (abs(_ROW - _COL) <= 2).astype(float)
_BOX /= _BOX.sum(axis=1, keepdims=True)
_DY, _DX = (np.subtract.outer(i.ravel(), i.ravel()) for i in (_ROW, _COL))
_Y, _X = np.mgrid[0:8, -7:8].reshape(2, -1)
_LAGS = np.maximum(abs(_X), _Y) >= 2
_Y, _X = _Y[_LAGS], _X[_LAGS]


def _preview(image: Image.Image, bounds: tuple[int, int]) -> Image.Image:
    scale = max(image.width / bounds[0], image.height / bounds[1], 1)
    if scale == 1:
        return image
    size = tuple(max(1, round(s / scale)) for s in image.size)
    return image.resize(size, Image.Resampling.LANCZOS, reducing_gap=2.0)


def _cells(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    """Pool the luminance structure tensor. Opposite gradients describe one edge."""
    gray = np.pad(np.asarray(image.convert("L"), np.float32) / 255, 1, mode="edge")
    dx = gray[1:-1, 2:] - gray[1:-1, :-2]
    dy = gray[2:, 1:-1] - gray[:-2, 1:-1]
    rows = np.arange(16) * image.height // 16
    cols = np.arange(16) * image.width // 16
    # reduceat takes one sample on a repeated boundary in a very narrow image.
    h = np.maximum(1, np.diff(rows, append=image.height))
    w = np.maximum(1, np.diff(cols, append=image.width))
    area = h[:, None] * w

    def mean(a: np.ndarray) -> np.ndarray:
        return np.add.reduceat(np.add.reduceat(a, rows, axis=0), cols, axis=1) / area

    xx, xy, yy = mean(dx * dx), mean(dx * dy), mean(dy * dy)
    power = xx + yy
    strength = np.sqrt(power * 0.5)
    # RMS edge strength times local coherence times (cos 2a, sin 2a)
    # where a is the angle of the edge normal in the upright image.
    scale = strength / np.maximum(power, 1e-12)
    u, v = (xx - yy) * scale, 2 * xy * scale

    # Prominence uses color and texture contrast independently of direction.
    rgb = np.asarray(image.resize((16, 16), Image.Resampling.BOX), float) / 255
    planes = np.moveaxis(rgb, -1, 0)
    contrast = np.mean((planes - _BOX @ planes @ _BOX.T) ** 2, axis=0)
    contrast += 0.25 * np.maximum(strength - _BOX @ strength @ _BOX.T, 0) ** 2
    contrast[contrast < 1e-14] = 0
    focus = contrast / max(contrast.sum(), 1e-12)
    total = max(strength.sum(), 1e-12)
    profile = np.array(
        [
            strength.mean(),
            np.hypot(u, v).sum() / total,
            abs(u).sum() / total,
            abs(v).sum() / total,
            np.hypot(u.sum(), v.sum()) / total,
            np.sqrt(contrast.max() / 1.25),
            np.sum(focus**2),
        ]
    )
    cells = np.stack((strength, u, v, focus), axis=-1).reshape(256, 4)
    return cells, profile


def _reflection(field: np.ndarray) -> tuple[float, float]:
    """Match distinct rows about candidate axes through the middle half."""
    # Both reflections negate sin(2a). A row cannot match itself.
    dots = np.einsum("ijk,ljk->il", field, field * (1, 1, -1))
    np.fill_diagonal(dots, 0)
    scores = np.bincount(_AXES, dots.ravel()) / max(np.sum(field**2), 1e-12)
    return max(0, scores[15]), max(0, scores[7:24].max())


def _repetition(field: np.ndarray) -> tuple[float, ...]:
    """Find peaks in linear autocorrelation at offsets of two to seven cells."""
    # Zero padding prevents a match between opposite edges by wrapping.
    spectrum = np.fft.rfft2(field, s=(32, 32), axes=(0, 1))
    corr = np.fft.irfft2((abs(spectrum) ** 2).sum(axis=2))
    corr /= max(corr[0, 0], 1e-12)
    sy, sx = np.sign(_Y), np.sign(_X)

    def peak(y: np.ndarray, x: np.ndarray) -> np.ndarray:
        value = corr[y, x]
        # A long straight edge also overlaps a shifted version of itself.
        # Require a local peak above the two flanking displacements.
        neighbors = 0.5 * (corr[y - sy, x - sx] + corr[y + sy, x + sx])
        return np.clip(value - np.maximum(0, neighbors), 0, 1)

    scores = peak(_Y, _X)
    return (
        scores[_Y == 0].max(),
        scores[_X == 0].max(),
        scores[(_Y != 0) & (_X != 0)].max(),
        np.minimum(scores, peak(2 * _Y, 2 * _X)).max(),
    )


def _rays(size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Double-angle normals for lines joining cell centers, in pixel geometry."""
    dx = _DX * (size[0] / size[1])
    d2 = dx**2 + _DY**2
    d2[_DX**2 + _DY**2 < 4] = np.inf  # exclude the focal cell and its neighbors
    return (_DY**2 - dx**2) / d2, -2 * dx * _DY / d2


def _lines(
    cells: np.ndarray, rays: tuple[np.ndarray, np.ndarray]
) -> tuple[np.ndarray, np.ndarray]:
    """Measure tangent support and nonparallel convergence at every cell."""
    strength, u, v, _ = cells.T
    weight = np.hypot(u, v)
    norm = np.maximum(weight, 1e-12)
    agreement = (rays[0] * u + rays[1] * v) / norm
    # Support falls linearly in double-angle cosine to zero at 15 degrees.
    threshold = np.sqrt(3) / 2
    votes = np.clip((agreement - threshold) / (1 - threshold), 0, 1)
    votes /= max(strength.sum(), 1e-12)
    lead, x, y = (votes @ np.stack((weight, u, v), axis=1)).T
    # The squared score equals the pairwise sum of twice the squared sine
    # between directions, weighted by support. Parallel lines contribute zero.
    convergence = np.sqrt(np.maximum(0, lead**2 - x**2 - y**2))
    return lead, convergence


def _layout(
    cells: np.ndarray, profile: np.ndarray, rays: tuple[np.ndarray, np.ndarray]
) -> tuple[np.ndarray, tuple[np.ndarray, ...]]:
    edges = cells[:, :3] - cells[:, :3].mean(axis=0)
    field = edges.reshape(16, 16, 3)
    focus = cells[:, 3]
    lead, convergence = _lines(cells, rays)
    layout = (
        *_reflection(field.transpose(1, 0, 2)),
        *_reflection(field),
        *_repetition(field),
        lead.max(),
        convergence.max(),
        convergence.max() - convergence.mean(),
        lead @ focus,
        convergence @ focus,
    )
    values = np.concatenate((profile, layout)).clip(0, 1).astype(np.float32)
    return values, (edges.ravel(), focus, lead, convergence)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    return np.clip(a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-12), -1, 1)


def measure(image: Image.Image) -> dict[str, np.ndarray]:
    """Measure one EXIF-upright RGB image without changing it or using metadata.

    The returned float32 vectors follow COLUMNS. The first seven global values
    are deliberately identical under the spatial control, hence zero in excess.
    Agreement compares the same locations, even if the two peak values tie.
    """
    if image.mode != "RGB" or min(image.size) < 1:
        raise ValueError("Expected a nonempty upright RGB image.")
    rays = _rays(image.size)
    large, a = _layout(*_cells(_preview(image, LARGE)), rays)
    cells, profile = _cells(_preview(image, SMALL))
    small, b = _layout(cells, profile, rays)
    shuffled, _ = _layout(cells[_SHUFFLE], profile, rays)
    agreement = [_cosine(x, y) for x, y in zip(a, b, strict=True)]
    survival = np.concatenate((np.minimum(large, small), small - large, agreement))
    return {
        "large": large,
        "small": small,
        "survival": survival.astype(np.float32),
        "shuffled": shuffled,
        "excess": small - shuffled,
    }
