"""Independent keeper selections for one exact collection, stored on device."""

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from photo_score.ingestion.discover import compute_image_id, discover_images
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.local import unique_photos

STRONGEST_FILE = ".photo-score-strongest.json"


def contains_directory(parent: Path, child: Path) -> bool:
    """Include aliases on case-insensitive volumes and existing symlinks."""
    root = parent.resolve()
    path = child.resolve()
    if path.is_relative_to(root):
        return True
    return root.exists() and any(
        p.exists() and root.samefile(p) for p in (path, *path.parents)
    )


def check_separate_folders(
    directory: Path, keepers: Path, output: Path | None = None
) -> None:
    """Keep the answer key out of discovery and symlink replacement."""
    for candidate in (directory, output):
        if candidate is None:
            continue
        if contains_directory(candidate, keepers) or contains_directory(
            keepers, candidate
        ):
            raise ValueError(
                "Keep the keeper folder separate from input and output folders."
            )


def collection_id(records: list[ImageRecord]) -> str:
    """Identify a set of contents across renames, moves and duplicate copies."""
    return collection_digest(r.image_id for r in records)


def collection_digest(image_ids: Iterable[str]) -> str:
    """Use the same set identity when the library already has the hashes."""
    ids = sorted(set(image_ids))
    if not ids:
        raise ValueError("Choose a folder containing photos.")
    return hashlib.sha256("\n".join(ids).encode()).hexdigest()


def validate_keepers(records: list[ImageRecord], keepers: list[str]) -> list[str]:
    if not keepers:
        raise ValueError("Choose at least one keeper for comparison.")
    if len(keepers) != len(set(keepers)):
        raise ValueError("A keeper can only appear once.")
    unmatched = set(keepers).difference(r.image_id for r in records)
    if unmatched:
        raise ValueError(
            f"{len(unmatched)} keeper(s) do not match an input photo. "
            "Choose unedited copies of the originals."
        )
    return keepers


def _strongest_key(
    records: list[ImageRecord], keepers: list[str], picks: list[str]
) -> dict:
    if not picks or len(picks) != len(set(picks)) or not set(picks) <= set(keepers):
        raise ValueError("The strongest choices must be distinct keepers.")
    return {
        "collection": collection_id(records),
        "edit": collection_digest(keepers),
        "strongest": sorted(picks),
    }


def write_strongest(
    folder: Path, records: list[ImageRecord], keepers: list[str], picks: list[str]
) -> None:
    """Keep the editor's strongest group with the copies, outside the input."""
    data = _strongest_key(records, keepers, picks)
    with (folder / STRONGEST_FILE).open("x", encoding="utf-8") as file:
        json.dump(data, file)


def read_strongest(
    folder: Path, records: list[ImageRecord], keepers: list[str]
) -> set[str] | None:
    """Use only an explicit group bound to this exact collection and edit."""
    path = folder / STRONGEST_FILE
    try:
        if path.is_symlink():
            raise ValueError
        if not path.exists():
            return None
        if not path.is_file() or path.stat().st_size > 512 + 80 * len(keepers):
            raise ValueError
        data = json.loads(path.read_text(encoding="utf-8"))
        picks = data.get("strongest") if isinstance(data, dict) else None
        if not isinstance(picks, list) or not all(isinstance(p, str) for p in picks):
            raise ValueError
        if data != _strongest_key(records, keepers, picks):
            raise ValueError
        return set(picks)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(
            "The strongest choices do not match this collection and edit."
        ) from exc


def folder_keepers(records: list[ImageRecord], folder: Path) -> list[str]:
    """Match original copies even after renaming, without counting sidecar files."""
    if not folder.is_dir():
        raise ValueError("Select a folder of keepers.")
    original_ids = {r.image_id for r in records}
    sizes: set[int] = set()

    def renamed(path: Path) -> bool:
        # Also validate unmatched images. Ignoring an edited keeper could turn
        # a failure into a pass. Image.open only needs the header here.
        try:
            with Image.open(path):
                return True
        except Image.DecompressionBombError:
            return True
        except UnidentifiedImageError:
            # Even an undecodable original belongs in the denominator. Avoid
            # hashing large unrelated files unless their size matches a source.
            if not sizes:
                sizes.update(r.file_path.stat().st_size for r in records)
            return (
                path.stat().st_size in sizes and compute_image_id(path) in original_ids
            )

    copies = unique_photos(discover_images(folder, strict=True, include_extra=renamed))
    return validate_keepers(records, [r.image_id for r in copies])


def reference_for(
    records: list[ImageRecord],
    cache: Cache,
    *,
    folder: Path | None = None,
    sealed: bool = False,
) -> list[str] | None:
    """Validate labels before starting the run. Never supply them to the scorer."""
    if folder is not None and sealed:
        raise ValueError("Choose a saved test or a keeper folder.")
    if folder is not None:
        return folder_keepers(records, folder)
    if sealed:
        ids = cache.get_keepers(collection_id(records))
        if ids is None:
            raise ValueError(
                "No saved test for these exact photos. "
                "Complete a blind review in the desktop app first."
            )
        return validate_keepers(records, ids)
    return None
