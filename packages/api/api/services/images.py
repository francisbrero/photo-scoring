"""Prepare images for cloud review and contact sheets."""

import pillow_heif
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()


def prepare_preview(source: Image.Image) -> Image.Image:
    """Apply orientation and render transparency on white, like the browser."""
    image = ImageOps.exif_transpose(source)
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        preview = Image.new("RGB", image.size, "white")
        preview.paste(rgba, mask=rgba.getchannel("A"))
        return preview
    return image if image.mode in ("RGB", "L") else image.convert("RGB")
