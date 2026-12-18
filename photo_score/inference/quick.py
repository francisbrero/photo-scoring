"""Offline screening with inexpensive image statistics. No model download."""

from math import exp, hypot, sqrt
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

from photo_score.inference.image_utils import load_and_preprocess_image
from photo_score.inference.schemas import MetadataResponse
from photo_score.storage.models import NormalizedAttributes


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


def _noise_sigma(gray: Image.Image) -> float:
    """Robust noise estimate from the diagonal component of each 2x2 block."""
    if min(gray.size) < 2:
        return 0.0
    # The alternating sum cancels horizontal and vertical gradients. Dividing by
    # two preserves the noise variance. Discard the wrapped row and column.
    diagonal = ImageChops.add(gray, ImageChops.offset(gray, 1, 1), 2)
    cross = ImageChops.add(
        ImageChops.offset(gray, 1, 0), ImageChops.offset(gray, 0, 1), 2
    )
    residual = ImageChops.difference(diagonal, cross).crop((1, 1, *gray.size))
    # Median absolute deviation for a centered Gaussian, in 8-bit intensity units.
    return ImageStat.Stat(residual).median[0] / 0.6745


def _detail(gray: Image.Image, energy: float) -> float:
    """Compare single-pixel detail with contrast at the scale of larger shapes."""
    if min(gray.size) < 3:
        return 0
    kernel = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, 0, 1, 0, 1, 0], scale=4)
    residual = ImageChops.difference(gray, gray.filter(kernel))
    interior = residual.crop((1, 1, gray.width - 1, gray.height - 1))
    # Lots of edges need not mean good focus. A blurred edge still contributes
    # to the coarse contrast but has little fine detail left.
    fine = ImageStat.Stat(interior).mean[0]
    return 1 - exp(-fine / (energy * 0.10 + 0.6))


def _layout(gray: Image.Image, noise: float) -> tuple[float, float, float, float]:
    """Estimate balance and separation between quiet and detailed regions."""
    coarse = gray.reduce(4) if min(gray.size) >= 12 else gray
    if min(coarse.size) < 3:
        return 0, 0, 0, 0
    dx = ImageChops.difference(
        ImageChops.offset(coarse, 1, 0), ImageChops.offset(coarse, -1, 0)
    )
    dy = ImageChops.difference(
        ImageChops.offset(coarse, 0, 1), ImageChops.offset(coarse, 0, -1)
    )
    edges = ImageChops.add(dx, dy, offset=-round(noise * 0.8)).crop(
        (1, 1, coarse.width - 1, coarse.height - 1)
    )
    cells = edges.resize((6, 6), Image.Resampling.BOX).tobytes()
    total = sum(cells)
    if not total:
        return 0, 0, 0, 0
    x = sum((i % 6 - 2.5) * v for i, v in enumerate(cells)) / total
    y = sum((i // 6 - 2.5) * v for i, v in enumerate(cells)) / total
    mean = total / 36
    spread = sqrt(sum((v - mean) ** 2 for v in cells) / 36)
    quiet = sum(edges.histogram()[:7]) / (edges.width * edges.height)
    return (
        mean,
        _clamp(1 - hypot(x, y) / 4),
        _clamp(spread / mean / 0.65),
        1 - exp(-quiet / 0.18),
    )


def measure(image: Image.Image) -> dict[str, float]:
    """Estimate six attributes on a bounded preview, as in the browser studio."""
    gray = image.convert("L")
    stats = ImageStat.Stat(gray)
    histogram = gray.histogram()
    shadows = sum(histogram[:6]) / stats.count[0]
    highlights = sum(histogram[250:]) / stats.count[0]
    # The five most common tones out of sixteen measure tonal simplicity.
    # A uniform histogram occupies 5/16. Blank frames are handled by signal.
    bins = [sum(histogram[i : i + 16]) for i in range(0, 256, 16)]
    dominant = sum(sorted(bins)[-5:]) / stats.count[0]
    simplicity = _clamp((dominant - 5 / 16) / 0.5)
    noise = _noise_sigma(gray)
    clean = 0.98 / (1 + (noise / 16) ** 3)
    variance = stats.var[0]
    signal = _clamp(1 - noise**2 / max(variance, 1))
    contrast = sqrt(max(0, variance - noise**2))
    energy, balance, separation, quiet = _layout(gray, noise)
    sharpness = _detail(gray, energy) * signal * clean
    # Suppress apparent simplicity in badly blurred or clipped frames.
    visible = signal * (1 - 0.6 * sqrt(highlights)) * sqrt(_clamp(sharpness / 0.55))
    structure = visible * (1 - exp(-energy / 8))
    r, g, b = image.convert("RGB").split()
    high = ImageChops.lighter(ImageChops.lighter(r, g), b)
    low = ImageChops.darker(ImageChops.darker(r, g), b)
    color = ImageStat.Stat(ImageChops.difference(high, low)).mean[0]
    mean = stats.mean[0]
    exposure = _clamp(
        1
        - 0.8 * sqrt(highlights)
        - 0.2 * sqrt(shadows)
        - 0.45 * highlights
        - 0.15 * shadows
    )
    return {
        "composition": structure * (0.50 * balance + 0.25 * quiet + 0.25 * simplicity),
        "subject_strength": structure
        * (0.24 + 0.20 * separation + 0.36 * simplicity + 0.20 * quiet),
        "visual_appeal": visible
        * (
            0.65 * (1 - exp(-contrast / 30))
            + 0.20 * _clamp(color / 60)
            + 0.15 * simplicity
        ),
        "sharpness": sharpness,
        "exposure_balance": exposure
        * _clamp(contrast / 32)
        * _clamp(min(mean, 255 - mean) / 45),
        "noise_level": clean,
    }


class QuickClient:
    model_name = "local/pillow"
    model_version = "quick-v3"

    def analyze_image(
        self, image_id: str, image_path: Path, model_version: str
    ) -> NormalizedAttributes:
        with load_and_preprocess_image(image_path, 512) as image:
            return NormalizedAttributes(
                image_id=image_id,
                model_name=self.model_name,
                model_version=self.model_version,
                **measure(image),
            )

    def analyze_metadata(self, image_path: Path) -> MetadataResponse:
        return MetadataResponse(description="Local pixel estimate")

    def __enter__(self) -> "QuickClient":
        return self

    def close(self) -> None:
        pass

    def __exit__(self, *args: object) -> None:
        self.close()
