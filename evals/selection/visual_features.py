"""Cache three Qwen visual summaries for the training albums only."""

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from PIL import Image, ImageOps

from photo_score.inference.local.artifacts import Artifact, CheckpointManager
from photo_score.storage.models import ImageRecord

from . import editor, editor_albums, expansion_albums, supplement

ROOT = editor_albums.ROOT / "visual"
REVISION = "qwen3-vl-embedding-288-v1"
CHECKPOINT = Artifact(
    "model.safetensors",
    "https://huggingface.co/mlx-community/Qwen3-VL-Embedding-2B-4bit/resolve/"
    "c713a965783416b9467b419f2d14ca6445847455/model.safetensors",
    1_782_040_155,
    "ed5031253cd44b5943be0fea381046259d391083af8620ccc9c50cf58f4d4976",
)


def development_trips() -> dict[str, list[ImageRecord]]:
    extra = expansion_albums.manifest() | supplement.manifest()
    return editor.load_trips(
        editor_albums.folders()
        | expansion_albums.folders(expansion_albums.EXPANSION, extra)
    )


def read(path: Path, ids: list[str]) -> np.ndarray:
    """Refuse partial or stale caches. Preserve training precision on replay."""
    with np.load(path, allow_pickle=False) as data:
        if data["revision"].item() != REVISION or not np.array_equal(data["ids"], ids):
            raise ValueError(f"Visual cache does not match the input in {path.name}.")
        values = data["features"]
    if (
        len(ids) != 100
        or len(set(ids)) != 100
        or ids != sorted(ids)
        or values.shape != (100, 3, 2048)
        or values.dtype != np.dtype("<f2")
    ):
        raise ValueError(
            "Expected 100 distinct frames with three feature vectors each."
        )
    vectors = values.astype(np.float32)
    lengths = np.linalg.norm(vectors, axis=-1, keepdims=True)
    if not np.allclose(lengths, 1, atol=0.001):
        raise ValueError("Invalid visual features.")
    return vectors / lengths


def save(path: Path, ids: list[str], vectors: np.ndarray) -> None:
    with NamedTemporaryFile(dir=path.parent) as temp:
        np.savez(temp, ids=ids, revision=REVISION, features=vectors.astype("<f2"))
        temp.flush()
        source = Path(temp.name)
        read(source, ids)
        path.hardlink_to(source)


def load_tower(checkpoint: Path):
    if not CHECKPOINT.valid(checkpoint):
        raise ValueError("Missing or changed visual model. Install it with --download.")
    import mlx.core as mx

    from ._qwen_image import Tower

    mx.set_memory_limit(1250 * 2**20)
    mx.set_cache_limit(64 * 2**20)
    return Tower(checkpoint)


def prepare(
    trips: dict[str, list[ImageRecord]], root: Path = ROOT, *, download: bool = False
) -> None:
    manager = CheckpointManager(root, REVISION, (CHECKPOINT,))
    if download:
        manager.download_model()
    store = root / REVISION / "features"
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    tower = None
    for name, photos in trips.items():
        path = store / f"{name}.npz"
        images = sorted(photos, key=lambda p: p.image_id)
        ids = [p.image_id for p in images]
        if path.exists():
            read(path, ids)
            continue
        if tower is None:
            tower = load_tower(manager.path / CHECKPOINT.filename)
        vectors = []
        for image in images:
            data = image.file_path.read_bytes()
            if hashlib.sha256(data).hexdigest() != image.image_id:
                raise ValueError(f"A file changed in {name}.")
            with Image.open(BytesIO(data)) as im:
                vectors.append(tower.encode(ImageOps.exif_transpose(im)))
        save(path, ids, np.stack(vectors))
        print(f"Cached {name}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download the pinned 1.78 GB checkpoint.",
    )
    args = parser.parse_args()
    prepare(development_trips(), download=args.download)
