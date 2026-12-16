"""Image discovery and file hashing."""

import hashlib
import logging
import os
from collections.abc import Callable, Iterator
from pathlib import Path

from photo_score.storage.models import ImageRecord, PhotoChangedError

DEFAULT_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".avif"}


def compute_image_id(file_path: Path) -> str:
    """Compute SHA256 hash of file contents."""
    with open(file_path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def image_record(path: Path, relative_path: str) -> ImageRecord:
    """Hash a local file and capture enough information to detect stale reads."""
    before = path.stat()
    record = ImageRecord(
        image_id=compute_image_id(path),
        file_path=path,
        relative_path=relative_path,
        filename=path.name,
    )
    record.track_source(before)
    return record


def _paths(root: Path, strict: bool, exclude: Path | None) -> Iterator[Path]:
    def failed(exc: OSError) -> None:
        if strict:
            raise ValueError(
                "Could not read every folder for the keeper test."
            ) from exc

    for folder, dirs, names in os.walk(root, onerror=failed):
        parent = Path(folder)
        if exclude is not None and parent.samefile(exclude):
            dirs.clear()
            continue
        yield from (parent / name for name in names)


def discover_images(
    root_path: Path,
    extensions: set[str] | None = None,
    *,
    strict: bool = False,
    exclude: Path | None = None,
    relative_paths: set[str] | None = None,
    include_extra: Callable[[Path], bool] | None = None,
) -> list[ImageRecord]:
    """Recursively discover all images under root_path.

    Args:
        root_path: Root directory to scan.
        extensions: Set of allowed extensions (with leading dot).
                   Defaults to common JPEG, PNG, HEIF, WebP and AVIF formats.
        strict: Fail an evaluation if any supported file cannot be hashed.
        exclude: Existing output folder to skip before reading any of its links.
        relative_paths: Hash only these exact paths found by the directory walk.
        include_extra: Optionally recognize files outside the extension list.

    Returns:
        List of ImageRecord, sorted by relative path for determinism.
    """
    if extensions is None:
        extensions = DEFAULT_EXTENSIONS

    # Normalize extensions to lowercase
    extensions = {ext.lower() for ext in extensions}

    root_path = root_path.resolve()
    images: list[ImageRecord] = []

    for file_path in _paths(root_path, strict, exclude):
        known = file_path.suffix.lower() in extensions
        if not known and include_extra is None:
            continue

        relative = str(file_path.relative_to(root_path))
        if relative_paths is not None and relative not in relative_paths:
            continue
        try:
            if not file_path.is_file():
                if strict and known:
                    raise ValueError(f"Could not read {relative} for the keeper test.")
                continue
            # macOS can store metadata beside a photo as ._name.jpg. Require
            # the AppleDouble signature (RFC 1740) so genuine photos and
            # damaged originals with the same prefix still count.
            if file_path.name.startswith("._"):
                with file_path.open("rb") as header:
                    if header.read(4) == b"\x00\x05\x16\x07":
                        continue
            if not known and include_extra and not include_extra(file_path):
                continue
            images.append(image_record(file_path, relative))
        except (OSError, PhotoChangedError) as exc:
            if strict:
                raise ValueError(
                    f"Could not read {relative} for the keeper test."
                ) from exc
            logging.getLogger(__name__).warning("Skipping %s: %s", relative, exc)
            continue

    # Sort by relative path for deterministic ordering
    images.sort(key=lambda img: img.relative_path)

    return images
