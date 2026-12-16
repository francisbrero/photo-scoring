"""Shared image preprocessing utilities."""

import base64
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

MAX_IMAGE_DIMENSION = 2048

# Register HEIC/HEIF support
try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:
    pass


def prepare_preview(source: Image.Image) -> Image.Image:
    """Apply orientation and render transparency on white, like the browser."""
    image = ImageOps.exif_transpose(source)
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        preview = Image.new("RGB", image.size, "white")
        preview.paste(rgba, mask=rgba.getchannel("A"))
        return preview
    return image if image.mode in ("RGB", "L") else image.convert("RGB")


def load_oriented_image(image_path: Path) -> Image.Image:
    """Decode an original once, including orientation and transparency."""
    try:
        with Image.open(image_path) as source:
            return prepare_preview(source)
    except Image.DecompressionBombError as exc:
        raise ValueError(f"{image_path.name} exceeds the safe image size") from exc


def load_and_preprocess_image(
    image_path: Path, max_dimension: int = MAX_IMAGE_DIMENSION
) -> Image.Image:
    """Load image, apply EXIF transpose, convert to RGB, resize if needed."""
    img = load_oriented_image(image_path)
    img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
    return img


def encode_image_base64(image: Image.Image, quality: int = 85) -> tuple[str, str]:
    """Encode PIL Image to base64 JPEG.

    Returns:
        Tuple of (base64_data, media_type).
    """
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    base64_data = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return base64_data, "image/jpeg"
