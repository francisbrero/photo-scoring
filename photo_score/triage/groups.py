"""Conservative visual grouping for local triage. No photos leave the device."""

import itertools
from calendar import timegm
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from math import sqrt
from pathlib import Path
from struct import error as StructError

from PIL import Image
from PIL.ExifTags import IFD, Base
from pydantic import BaseModel, Field

from photo_score.inference.image_utils import prepare_preview
from photo_score.storage.models import ImageRecord

FINGERPRINT_VERSION = "visual-v1"


class Fingerprint(BaseModel, frozen=True):
    """Cache by image ID and fingerprint version, independently of score weights."""

    aspect: float = Field(gt=0, allow_inf_nan=False)
    edges: int = Field(ge=0, lt=1 << 144)
    tones: int = Field(ge=0, lt=1 << 243)
    chroma: tuple[int, ...] = Field(min_length=18, max_length=18)
    second: int | None = None


def _bits(flags: Iterable[bool]) -> int:
    return sum(1 << i for i, flag in enumerate(flags) if flag)


def _capture_time(image: Image.Image) -> datetime | None:
    try:
        tags = image.getexif()
        raw = tags.get(Base.DateTimeOriginal) or tags.get_ifd(IFD.Exif).get(
            Base.DateTimeOriginal
        )
        if isinstance(raw, str):
            return datetime.strptime(raw, "%Y:%m:%d %H:%M:%S")
    except (OSError, ValueError, TypeError, KeyError, StructError):
        return None
    return None


def fingerprint_image(
    image: Image.Image, captured_at: datetime | None = None
) -> Fingerprint | None:
    """Measure an oriented, opaque preview. Flat or ambiguous frames stay separate."""
    if min(image.size) < 9:
        return None
    tile = image.resize((9, 9), Image.Resampling.LANCZOS, reducing_gap=2.0)
    gray = tile.convert("L").tobytes()
    mean = sum(gray) / 81
    deviation = sqrt(sum((v - mean) ** 2 for v in gray) / 81)
    if deviation < 7:
        return None

    # 72 horizontal and 72 vertical comparisons. Require changes of both
    # signs in each direction so even a steep, smooth gradient stays single.
    dx = [a - b for i, (a, b) in enumerate(itertools.pairwise(gray)) if i % 9 != 8]
    dy = [a - b for a, b in zip(gray, gray[9:])]
    for axis in (dx, dy):
        if sum(d > 5 for d in axis) < 3 or sum(d < -5 for d in axis) < 3:
            return None

    # Normalize tones within each frame so small exposure changes leave the
    # layout intact. Keep color in nine larger regions to reject hue changes.
    thresholds = (mean - deviation, mean, mean + deviation)
    color = tile.resize((3, 3)).convert("YCbCr").tobytes()
    taken = captured_at or _capture_time(image)
    return Fingerprint(
        aspect=image.width / image.height,
        edges=_bits(d > 0 for d in dx + dy),
        tones=_bits(v > level for v in gray for level in thresholds),
        chroma=tuple(color[1::3] + color[2::3]),
        second=timegm(taken.utctimetuple()) if taken else None,
    )


def fingerprint(path: Path) -> Fingerprint | None:
    """Use JPEG decoder subsampling and retain unreadable inputs as singletons."""
    try:
        with Image.open(path) as source:
            if source.format == "JPEG":
                source.draft("RGB", (96, 96))
            with prepare_preview(source) as image:
                return fingerprint_image(image)
    except (
        OSError,
        ValueError,
        SyntaxError,
        StructError,
        Image.DecompressionBombError,
    ):
        return None


def _near(a: Fingerprint, b: Fingerprint | None) -> bool:
    if b is None:
        return False
    # The bit counts reject most pairs before checking time or color.
    edges = (a.edges ^ b.edges).bit_count()
    if edges > 34:
        return False
    tones = (a.tones ^ b.tones).bit_count()
    if tones > 30 or abs(a.aspect - b.aspect) > 0.06 * min(a.aspect, b.aspect):
        return False
    # Brief bursts can contain a little more camera or subject movement.
    if (edges > 26 or tones > 24) and (
        a.second is None or b.second is None or abs(a.second - b.second) > 3
    ):
        return False
    if a.chroma == b.chroma:
        return True
    return sum(abs(x - y) for x, y in zip(a.chroma, b.chroma)) <= 10 * len(a.chroma)


def group_fingerprints(
    fingerprints: Mapping[str, Fingerprint | None],
    *,
    cancelled: Callable[[], bool] | None = None,
) -> list[list[str]]:
    """Group in input order. Each new member must match every existing member."""
    groups: list[list[str]] = []
    for image_id, candidate in fingerprints.items():
        if cancelled and cancelled():
            return []
        if candidate is None:
            groups.append([image_id])
            continue
        for group in groups:
            if not _near(candidate, fingerprints[group[0]]):
                continue
            # Prevent a chain of small differences from merging distinct scenes.
            if all(_near(candidate, fingerprints[key]) for key in group[1:]):
                group.append(image_id)
                break
        else:
            groups.append([image_id])
    return groups


def group_photos(
    records: list[ImageRecord],
    *,
    cancelled: Callable[[], bool] | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> list[list[str]]:
    """Fingerprint each distinct input once. Discard partial groups on cancellation."""
    from photo_score.triage.local import unique_photos

    unique = unique_photos(records)
    fingerprints = {}
    for index, record in enumerate(unique):
        if cancelled and cancelled():
            return []
        if progress:
            progress(index, len(unique))
        fingerprints[record.image_id] = fingerprint(record.file_path)
    return group_fingerprints(fingerprints, cancelled=cancelled)
