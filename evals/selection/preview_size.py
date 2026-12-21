"""Generate and combine views of a photo without touching the application cache."""

import numpy as np
from PIL import Image, ImageOps

VIEWS = ("original", "mirror", "small", "small-mirror")
PAIRS = {
    "orientations-full": (0, 1),
    "orientations-small": (2, 3),
    "sizes": (0, 2),
    "sizes-mirror": (1, 3),
    "all": (0, 1, 2, 3),
}


def preview(upright: Image.Image, view: str) -> Image.Image:
    """An upright RGB frame, with or without the review sheet size limit."""
    if view not in VIEWS:
        raise ValueError("Unknown preview.")
    frame = upright.convert("RGB")
    if view in ("small", "small-mirror"):
        frame.thumbnail((196, 166), Image.Resampling.LANCZOS)
    if view in ("mirror", "small-mirror"):
        return ImageOps.mirror(frame)
    return frame


def feature_mean(views: np.ndarray) -> np.ndarray:
    """Normalize each of three measurements separately, then again after averaging."""
    v = np.asarray(views, dtype=np.float32)
    if (
        v.ndim != 4
        or v.shape[0] != 4
        or v.shape[2] != 3
        or not v.size
        or not np.isfinite(v).all()
    ):
        raise ValueError("Expected four views of three vectors per photo.")

    def unit(x: np.ndarray) -> np.ndarray:
        lengths = np.linalg.norm(x, axis=-1, keepdims=True)
        if not (np.isfinite(lengths) & (lengths > 1.0e-7)).all():
            raise ValueError("No direction for this measurement.")
        return x / lengths

    return unit(unit(v).mean(axis=0))


def shifts(scores: np.ndarray, averaged_features: np.ndarray) -> dict[str, np.ndarray]:
    """Two rows per view. Adjust neural opening merit and final coverage separately."""
    a = np.asarray(scores, dtype=np.float64)
    b = np.asarray(averaged_features, dtype=np.float64)
    if (
        a.ndim != 3
        or a.shape[:2] != (4, 2)
        or a.shape[2] < 2
        or b.shape != a.shape[1:]
        or not np.isfinite(a).all()
        or not np.isfinite(b).all()
    ):
        raise ValueError("Inconsistent opening or coverage scores.")

    def delta(m: np.ndarray) -> np.ndarray:
        return (m - a[0]) * np.array([[0.5], [1.0]])

    out = {name: delta(a[i]) for i, name in enumerate(VIEWS) if i}
    out.update(
        {name: delta(a[list(indices)].mean(axis=0)) for name, indices in PAIRS.items()}
    )
    out["features"] = delta(b)
    return out
