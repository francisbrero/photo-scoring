"""Store the optional PE-Core and FGAesQ views used to fit the selection model."""

import argparse
import base64
import hashlib
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from photo_score.inference.local.scene_models import REVISION, SceneModels
from photo_score.storage.models import ImageRecord

from . import editor, editor_albums, expansion_albums, scale, visual_features

ROOT = editor_albums.ROOT / "scene"


def development_trips() -> dict[str, list[ImageRecord]]:
    more, _ = scale.training(192)
    return visual_features.development_trips() | editor.load_trips(
        expansion_albums.folders(expansion_albums.EXPANSION, more)
    )


def _normalize(raw: np.ndarray, width: int) -> np.ndarray:
    if raw.shape != (100, width) or raw.dtype != np.dtype("<f2"):
        raise ValueError(f"Expected 100 half-precision vectors of width {width}.")
    rows = raw.astype(np.float32)
    norm = np.linalg.norm(rows, axis=1, keepdims=True)
    if not (np.isfinite(norm) & (np.abs(norm - 1) <= 0.001)).all():
        raise ValueError("Invalid scene feature norm.")
    return rows / norm


def read(path: Path, ids: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Require the same inputs and revision, with one pair per distinct photo."""
    with np.load(path, allow_pickle=False) as data:
        if (
            len(ids) != 100
            or sorted(set(ids)) != ids
            or not np.array_equal(data["ids"], ids)
            or data["revision"].item() != REVISION
        ):
            raise ValueError(f"Scene cache does not match the input in {path.name}.")
        return _normalize(data["perception"], 1024), _normalize(data["aesthetics"], 768)


def save(
    path: Path, ids: list[str], perception: np.ndarray, aesthetics: np.ndarray
) -> None:
    with NamedTemporaryFile(dir=path.parent) as temp:
        np.savez(
            temp,
            ids=ids,
            revision=REVISION,
            perception=perception.astype("<f2"),
            aesthetics=aesthetics.astype("<f2"),
        )
        temp.flush()
        source = Path(temp.name)
        read(source, ids)
        path.hardlink_to(source)


def prepare(
    trips: dict[str, list[ImageRecord]], root: Path = ROOT, *, download: bool = False
) -> None:
    store = root / REVISION / "features"
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    model = SceneModels()
    if download:
        model.manager.download_model()
    for name, photos in trips.items():
        path = store / f"{name}.npz"
        images = sorted(photos, key=lambda p: p.image_id)
        ids = [p.image_id for p in images]
        if path.exists():
            read(path, ids)
            continue
        vectors = []
        for image in images:
            if (
                hashlib.sha256(image.file_path.read_bytes()).hexdigest()
                != image.image_id
            ):
                raise ValueError(f"A file changed in {name}.")
            result = model.assess(image.file_path)
            # Keep the encoder's original half-precision values. Calling vectors()
            # here would normalize, then round a second time on disk.
            vectors.append(
                tuple(
                    np.frombuffer(base64.b64decode(value, validate=True), dtype="<f2")
                    for value in (result.perception, result.aesthetics)
                )
            )
        pe, fg = zip(*vectors, strict=True)
        save(path, ids, np.stack(pe), np.stack(fg))
        print(f"Cached {name}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download", action="store_true", help="Install the scene models."
    )
    args = parser.parse_args()
    prepare(development_trips(), download=args.download)
