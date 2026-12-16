"""Output handling for triage results.

Creates symlink folders containing selected photos.
"""

import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from photo_score.ingestion.discover import DEFAULT_EXTENSIONS

logger = logging.getLogger(__name__)


def check_test_output(directory: Path) -> None:
    """Only links that will be replaced may share a test's output folder."""

    def failed(error: OSError) -> None:
        raise error

    if not directory.exists():
        return
    for folder, _, names in os.walk(directory, onerror=failed):
        for name in names:
            photo = Path(folder) / name
            if photo.suffix.lower() not in DEFAULT_EXTENSIONS:
                continue
            if photo.parent != directory or not photo.is_symlink():
                raise ValueError(
                    "The output contains other photos. Use a separate output "
                    "folder so the keeper test counts every photo shown."
                )


def create_selection_folder(
    selected_paths: list[Path],
    output_dir: Path,
    overwrite: bool = False,
) -> int:
    """Create a folder with symlinks to selected photos.

    Args:
        selected_paths: List of paths to selected photos.
        output_dir: Directory to create symlinks in.
        overwrite: If True, refresh symlinks and preserve all regular files.

    Returns:
        Number of symlinks created.

    Raises:
        FileExistsError: If output_dir exists and overwrite is False.
    """
    existing = output_dir.exists()
    if existing and not overwrite:
        raise FileExistsError(
            f"Output directory already exists: {output_dir}. Use --overwrite to replace."
        )
    output_dir.mkdir(parents=True, exist_ok=overwrite)
    try:
        previous = {
            p: p.lstat()
            for p in output_dir.iterdir()
            if p.is_symlink() and p.suffix.lower() in DEFAULT_EXTENSIONS
        }
        used = {p.name.casefold() for p in output_dir.iterdir() if p not in previous}
        # A filesystem may deny symlink creation or run out of space. Build the
        # entire new set before touching any existing selection.
        with TemporaryDirectory(dir=output_dir) as temp:
            for src in selected_paths:
                name = src.name
                suffix = 0
                while name.casefold() in used:
                    suffix += 1
                    name = f"{src.stem}_{suffix}{src.suffix}"
                used.add(name.casefold())
                os.symlink(src.resolve(strict=True), Path(temp) / name)
            for staged in Path(temp).iterdir():
                dest = output_dir / staged.name
                if dest.exists() and not dest.is_symlink():
                    raise FileExistsError(f"Destination changed: {dest}")
                staged.replace(dest)
            for item, original in previous.items():
                if item.is_symlink() and item.lstat() == original:
                    item.unlink()
    except OSError:
        if not existing and not any(output_dir.iterdir()):
            output_dir.rmdir()
        raise

    logger.info("Created %d symlinks in %s", len(selected_paths), output_dir)
    return len(selected_paths)


def create_selection_manifest(
    selected_paths: list[Path],
    output_path: Path,
    input_dir: Path | None = None,
) -> None:
    """Create a text manifest file listing selected photos.

    Args:
        selected_paths: List of paths to selected photos.
        output_path: Path to the manifest file.
        input_dir: If provided, paths are written relative to this directory.
    """
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("# Triage Selection Manifest\n")
        f.write(f"# Total: {len(selected_paths)} photos\n\n")

        for path in selected_paths:
            if input_dir:
                try:
                    rel_path = path.relative_to(input_dir)
                    f.write(f"{rel_path}\n")
                except ValueError:
                    f.write(f"{path}\n")
            else:
                f.write(f"{path}\n")

    logger.info(f"Wrote manifest with {len(selected_paths)} entries to {output_path}")
