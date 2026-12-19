"""Resumable install and verification of versioned local model files."""

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx


@dataclass(frozen=True)
class Artifact:
    filename: str
    url: str
    size: int
    sha256: str

    def valid(self, path: Path) -> bool:
        if not path.is_file() or path.stat().st_size != self.size:
            return False
        with path.open("rb") as file:
            return hashlib.file_digest(file, "sha256").hexdigest() == self.sha256


def _download(client: httpx.Client, item: Artifact, folder: Path) -> None:
    dest = folder / item.filename
    if item.valid(dest):
        return
    part = dest.with_suffix(".part")
    offset = part.stat().st_size if part.exists() else 0
    if offset >= item.size:
        if item.valid(part):
            part.replace(dest)
            return
        offset = 0

    headers = {"Range": f"bytes={offset}-"} if offset else {}
    with client.stream("GET", item.url, headers=headers) as response:
        response.raise_for_status()
        if response.status_code == 206:
            if not response.headers.get("content-range", "").startswith(
                f"bytes {offset}-"
            ):
                raise OSError("Unexpected model download range.")
        else:
            offset = 0  # The host may not support resuming a partial file.
        with part.open("ab" if offset else "wb") as file:
            for chunk in response.iter_bytes(256 * 1024):
                if file.tell() + len(chunk) > item.size:
                    raise OSError("Unexpected model size.")
                file.write(chunk)
    if not item.valid(part):
        raise OSError("Model download failed verification. Retry to finish setup.")
    part.replace(dest)


class CheckpointManager:
    """A pinned set of local weights shared by the desktop and CLI."""

    def __init__(self, model_dir: Path, revision: str, artifacts: tuple[Artifact, ...]):
        self.path = model_dir / revision
        self.artifacts = artifacts
        self.revision = revision

    def is_model_available(self) -> bool:
        try:
            return all(
                (self.path / f.filename).stat().st_size == f.size
                for f in self.artifacts
            )
        except OSError:
            return False

    def download_model(self) -> Path:
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        with httpx.Client(follow_redirects=True, timeout=180) as client:
            for item in self.artifacts:
                _download(client, item, self.path)
        return self.path

    def downloaded(self) -> int:
        total = 0
        for item in self.artifacts:
            dest = self.path / item.filename
            part = dest.with_suffix(".part")
            if part.exists():
                total += min(item.size, part.stat().st_size)
            elif dest.is_file():
                total += min(item.size, dest.stat().st_size)
        return total

    def delete_model(self) -> None:
        if self.path.is_dir():
            shutil.rmtree(self.path)
