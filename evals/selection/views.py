"""Test the sensitivity of the local ranking to horizontal reflection, offline."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageOps

from evals.triage.metrics import ranks
from photo_score.inference.local import apple, curator
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.selection import blend, saved_rating

REFLECTED = "eval/vision-mirror-512-v1"


def reflected_score(cache: Cache, photo: ImageRecord) -> float:
    """Only public benchmark photos. Store the extra measurement in eval.db."""
    photo.require_current()
    key = photo.image_id, REFLECTED, apple.revision()
    saved = cache.get_inference(*key)
    if saved is not None:
        return 100 * apple.VisionRating.model_validate(saved.raw_response).score
    with TemporaryDirectory() as work:
        path = Path(work) / "preview.jpg"
        with Image.open(photo.file_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((512, 512), Image.Resampling.LANCZOS)
            ImageOps.mirror(image).save(path, quality=95, subsampling=0)
        result = apple.assess(path)
        photo.require_current()
    cache.store_inference(*key, result.model_dump())
    return 100 * result.score


def view_scores(cache: Cache, photos: list[ImageRecord]) -> dict[str, dict[str, float]]:
    """Construct the registered orders without any reference or scene metadata."""
    native, reflected, aesthetic = {}, {}, {}
    for photo in photos:
        key = photo.image_id
        a = saved_rating(key, cache, (apple.MODEL, apple.revision()))
        b = saved_rating(key, cache, (curator.MODEL, curator.REVISION))
        if a is None or b is None:
            raise ValueError("Run Apple Vision + Curator on the full benchmark first.")
        native[key], aesthetic[key] = a, b
        reflected[key] = reflected_score(cache, photo)
    columns = [ranks(list(d.values())) for d in (native, reflected, aesthetic)]
    return {
        "reference": blend(native, aesthetic),
        "three views": {
            key: sum(col[i] for col in columns) / 3 for i, key in enumerate(native)
        },
        "reflected control": blend(reflected, aesthetic),
    }
