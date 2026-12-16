"""Image discovery and file hashing."""

import hashlib
import logging
import os
from collections.abc import Iterator
from pathlib import Path

from photo_score.storage.models import ImageRecord

DEFAULT_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".avif"}


def compute_image_id(file_path: Path) -> str:
    """Compute SHA256 hash of file contents."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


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
) -> list[ImageRecord]:
    """Recursively discover all images under root_path.

    Args:
        root_path: Root directory to scan.
        extensions: Set of allowed extensions (with leading dot).
                   Defaults to common JPEG, PNG, HEIF, WebP and AVIF formats.
        strict: Fail an evaluation if any supported file cannot be hashed.
        exclude: Existing output folder to skip before reading any of its links.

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
        if file_path.suffix.lower() not in extensions:
            continue

        relative = file_path.relative_to(root_path)
        try:
            if not file_path.is_file():
                if strict:
                    raise ValueError(f"Could not read {relative} for the keeper test.")
                continue
            image_id = compute_image_id(file_path)
        except OSError as exc:
            if strict:
                raise ValueError(
                    f"Could not read {relative} for the keeper test."
                ) from exc
            logging.getLogger(__name__).warning("Skipping %s: %s", relative, exc)
            continue

        images.append(
            ImageRecord(
                image_id=image_id,
                file_path=file_path,
                relative_path=str(relative),
                filename=file_path.name,
            )
        )

    # Sort by relative path for deterministic ordering
    images.sort(key=lambda img: img.relative_path)

    return images
