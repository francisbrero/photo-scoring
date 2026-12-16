"""Copy a reviewed selection without replacing files in the destination."""

import hashlib
import shutil
from collections.abc import Callable
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel

from photo_score.ingestion.discover import DEFAULT_EXTENSIONS


class CopyRequest(BaseModel):
    directory: Path
    destination: Path
    selected: dict[str, str]  # relative path to content hash at review time
    keeper_folder: Path | None = None


def _copy_one(src: Path, image_id: str, dest: Path):
    with src.open("rb") as source:
        suffix = 0
        dst = dest / src.name
        while True:
            try:
                output = dst.open("xb")
                break
            except FileExistsError:
                suffix += 1
                dst = dest / f"{src.stem}_{suffix}{src.suffix}"
        try:
            digest = hashlib.sha256()
            with output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
                    digest.update(chunk)
            if digest.hexdigest() != image_id:
                raise ValueError("Original changed since review")
            shutil.copystat(src, dst)
        except (OSError, ValueError):
            # Only remove the incomplete file we just created exclusively.
            dst.unlink(missing_ok=True)
            raise


def copy_originals(
    files: dict[Path, str],
    dest: Path,
    *,
    on_first_copy: Callable[[], None] | None = None,
) -> dict:
    copied = 0
    try:
        dest.mkdir(parents=True, exist_ok=True)
        for src, image_id in files.items():
            if src.suffix.lower() not in DEFAULT_EXTENSIONS or not src.is_file():
                raise ValueError("Missing or unsupported photo")
            _copy_one(src, image_id, dest)
            copied += 1
            if copied == 1 and on_first_copy is not None:
                on_first_copy()
    except (OSError, ValueError) as exc:
        raise HTTPException(
            409,
            f"Copied {copied} of {len(files)}. Check the original files and destination, then refresh the folder.",
        ) from exc
    return {"copied": copied, "destination": str(dest)}
