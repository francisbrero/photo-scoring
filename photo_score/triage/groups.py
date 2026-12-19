"""Conservative visual grouping for local triage. No photos leave the device."""

import itertools
from calendar import timegm
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from functools import cached_property
from math import sqrt
from pathlib import Path
from struct import error as StructError

from PIL import Image
from pydantic import BaseModel, Field, field_validator

from photo_score.inference.image_utils import prepare_preview
from photo_score.ingestion.metadata import capture_time
from photo_score.storage.models import ImageRecord

FINGERPRINT_VERSION = "visual-v2"
_SIDE = 48
_PIXELS = _SIDE * _SIDE
_COLORS = 8**3
_TILES = 6
_REFRAME_SECONDS = 15
# Keep a bin centered on neutral chroma, with more resolution near grey.
_CHROMA = tuple(max(0, min(7, 4 + (v - 128 + 12) // 24)) for v in range(256))


class Fingerprint(BaseModel, frozen=True):
    """Cache by image ID and fingerprint version, independently of score weights."""

    aspect: float = Field(gt=0, allow_inf_nan=False)
    edges: int = Field(ge=0, lt=1 << 144)
    tones: int = Field(ge=0, lt=1 << 243)
    chroma: tuple[int, ...] = Field(min_length=18, max_length=18)
    second: int | None = None
    tiles: dict[int, int] | None = None

    @field_validator("tiles")
    @classmethod
    def _check_counts(cls, counts: dict[int, int] | None) -> dict[int, int] | None:
        if counts is not None:
            totals = [0] * _TILES
            for key, count in counts.items():
                if not 0 <= key < _TILES * _COLORS or count < 1:
                    raise ValueError("Invalid color bin.")
                totals[key // _COLORS] += count
            if totals != [_PIXELS // _TILES] * _TILES:
                raise ValueError("Incomplete color layout.")
        return counts

    @cached_property
    def palette_size(self) -> int:
        """Ignore small accents and noise occupying less than 2% of the frame."""
        colors: Counter[int] = Counter()
        for key, count in (self.tiles or {}).items():
            colors[key % _COLORS] += count
        return sum(count * 50 >= _PIXELS for count in colors.values())


def _tile_counts(image: Image.Image) -> dict[int, int]:
    """Sparse YCbCr histograms in two columns and three rows."""
    data = image.resize((_SIDE, _SIDE), Image.Resampling.BOX).convert("YCbCr").tobytes()
    counts: Counter[int] = Counter()
    for i, (y, cb, cr) in enumerate(zip(data[::3], data[1::3], data[2::3])):
        row, col = divmod(i, _SIDE)
        tile = 2 * (row // (_SIDE // 3)) + col // (_SIDE // 2)
        color = (y // 32) * 64 + _CHROMA[cb] * 8 + _CHROMA[cr]
        counts[tile * _COLORS + color] += 1
    return dict(counts)


def _same_layout(a: Fingerprint, b: Fingerprint) -> bool:
    """Allow some camera movement while retaining the distribution in each tile."""
    if not a.tiles or not b.tiles:
        return False
    colors = min(a.palette_size, b.palette_size)
    if colors < 7:
        return False
    # Bhattacharyya coefficient. Simple palettes need a closer match.
    overlap = sum(sqrt(count * b.tiles.get(key, 0)) for key, count in a.tiles.items())
    return overlap / _PIXELS >= (0.82 if colors >= 10 else 0.84)


def _bits(flags: Iterable[bool]) -> int:
    return sum(1 << i for i, flag in enumerate(flags) if flag)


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
    taken = captured_at or capture_time(image)
    return Fingerprint(
        aspect=image.width / image.height,
        edges=_bits(d > 0 for d in dx + dy),
        tones=_bits(v > level for v in gray for level in thresholds),
        chroma=tuple(color[1::3] + color[2::3]),
        second=timegm(taken.utctimetuple()) if taken else None,
        tiles=_tile_counts(image) if taken else None,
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
    # Without two nearby camera times, keep the strict edge and tone test.
    edges = (a.edges ^ b.edges).bit_count()
    gap = (
        abs(a.second - b.second)
        if a.second is not None and b.second is not None
        else None
    )
    nearby = gap is not None and gap <= _REFRAME_SECONDS
    if edges > 34 and not nearby:
        return False
    if abs(a.aspect - b.aspect) > 0.06 * min(a.aspect, b.aspect):
        return False
    tones = (a.tones ^ b.tones).bit_count()
    aligned = (edges <= 26 and tones <= 24) or (
        gap is not None and gap <= 3 and edges <= 34 and tones <= 30
    )
    if not aligned and not nearby:
        return False
    if sum(abs(x - y) for x, y in zip(a.chroma, b.chroma)) > 10 * len(a.chroma):
        return False
    return aligned or _same_layout(a, b)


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
