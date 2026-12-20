"""The scene feature cache and model setup work without MLX or downloaded weights."""

import base64
import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pytest
from PIL import Image

from photo_score.inference.errors import (
    InvalidReview,
    LocalInferenceError,
    ModelNotAvailableError,
)
from photo_score.inference.local import _fgaesq, scene_models, siglip
from photo_score.inference.local.artifacts import Artifact


def vectors() -> tuple[np.ndarray, np.ndarray]:
    perception, aesthetics = np.zeros(1024, np.float32), np.zeros(768, np.float32)
    perception[:2] = [0.6, -0.8]
    aesthetics[-2:] = [0.8, 0.6]
    return perception, aesthetics


def test_cached_scene_vectors_reproduce_half_precision_round_trip() -> None:
    first, second = vectors()
    result = scene_models.Assessment.from_vectors(first, second)
    assert base64.b64decode(result.perception) == first.astype("<f2").tobytes()
    assert base64.b64decode(result.aesthetics) == second.astype("<f2").tobytes()
    saved = scene_models.Assessment.model_validate_json(result.model_dump_json())
    for actual, expected in zip(saved.vectors(), (first, second), strict=True):
        rounded = expected.astype("<f2").astype(np.float32)
        assert actual.dtype == np.float32
        np.testing.assert_array_equal(actual, rounded / np.linalg.norm(rounded))


@pytest.mark.parametrize("index", [0, 1])
def test_reject_invalid_scene_features_before_and_after_caching(index: int) -> None:
    pair = list(vectors())
    data = scene_models.Assessment.from_vectors(*pair).model_dump()
    field = ("perception", "aesthetics")[index]
    for bad in (0, 2, np.nan, np.inf):
        pair[index].fill(0)
        pair[index][0] = bad
        with pytest.raises(ValueError):
            scene_models.Assessment.from_vectors(*pair)
        raw = base64.b64encode(pair[index].astype("<f2").tobytes()).decode()
        with pytest.raises(ValueError):
            scene_models.Assessment.model_validate({**data, field: raw})
    pair[index] = pair[index].reshape(1, -1)
    with pytest.raises(ValueError, match="shape"):
        scene_models.Assessment.from_vectors(*pair)
    for broken in ("", "!" + data[field][1:], "A" * len(data[field])):
        with pytest.raises(ValueError):
            scene_models.Assessment.model_validate({**data, field: broken})


@pytest.fixture
def installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> scene_models.SceneModelsManager:
    files = (b"perception", b"aesthetics")
    artifacts = tuple(
        Artifact(item.filename, item.url, len(data), hashlib.sha256(data).hexdigest())
        for item, data in zip(scene_models.CHECKPOINTS, files, strict=True)
    )
    monkeypatch.setattr(scene_models, "CHECKPOINTS", artifacts)
    monkeypatch.setattr(siglip, "supported", lambda: True)
    manager = scene_models.SceneModelsManager(tmp_path)
    manager.path.mkdir()
    for artifact, data in zip(manager.artifacts, files, strict=True):
        (manager.path / artifact.filename).write_bytes(data)
    return manager


def test_scene_models_remain_offline_when_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = scene_models.SceneModels(scene_models.SceneModelsManager(tmp_path))
    monkeypatch.setattr(
        model.manager, "download_model", lambda: pytest.fail("download")
    )
    monkeypatch.setattr(siglip, "supported", lambda: False)
    with pytest.raises(ModelNotAvailableError, match="Apple silicon"):
        model.load()
    monkeypatch.setattr(siglip, "supported", lambda: True)
    with pytest.raises(ModelNotAvailableError, match="--scene-models"):
        model.load()
    assert not model.manager.path.exists()


@pytest.mark.parametrize("index", [0, 1])
def test_both_pinned_digests_checked_before_import(
    installed: scene_models.SceneModelsManager,
    monkeypatch: pytest.MonkeyPatch,
    index: int,
) -> None:
    artifact = installed.artifacts[index]
    (installed.path / artifact.filename).write_bytes(b"X" * artifact.size)
    assert installed.is_model_available()
    monkeypatch.setitem(sys.modules, "photo_score.inference.local._scene_mlx", None)
    with pytest.raises(ModelNotAvailableError, match="--scene-models"):
        scene_models.SceneModels(installed).load()


def test_scene_models_load_once_and_apply_exif_orientation(
    installed: scene_models.SceneModelsManager,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    module = "photo_score.inference.local._scene_mlx"
    monkeypatch.setitem(sys.modules, module, None)
    model = scene_models.SceneModels(installed)
    with pytest.raises(LocalInferenceError, match="--extra siglip"):
        model.load()
    loads = []

    class Encoder:
        def __init__(self, *paths: Path):
            loads.append(paths)

        def encode(self, image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
            assert image.size == (20, 10)
            return vectors()

    monkeypatch.setitem(sys.modules, module, SimpleNamespace(Encoder=Encoder))
    path = tmp_path / "photo.jpg"
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (10, 20)).save(path, exif=exif)
    assert model.assess(path) == scene_models.Assessment.from_vectors(*vectors())
    model.load()
    with pytest.raises(InvalidReview):
        model.assess(tmp_path / "missing.jpg")
    assert loads == [tuple(installed.path / f.filename for f in installed.artifacts)]


def test_fgaesq_reads_only_fixed_size_raw_tensor_buffers(tmp_path: Path) -> None:
    path = tmp_path / "weights.pt"
    values = np.arange(2 * 768, dtype="<f4").reshape(1, 2, 768)
    with ZipFile(path, "w") as archive:
        archive.writestr("archive/data.pkl", b"unreadable metadata")
        archive.writestr("archive/data/1", values.tobytes())
        archive.writestr("archive/data/2", b"too short")
    weights = _fgaesq.weights(path)
    name, data = next(weights)
    assert name == "scale_embedding"
    np.testing.assert_array_equal(data, values)
    with pytest.raises(ValueError, match="tensor size"):
        next(weights)


def test_bicubic_positions_preserve_class_and_use_corrected_grid_scale() -> None:
    # Interpolate coordinate ramps. The outer samples include the cubic
    # overshoot from the clamped edges of the original 14 × 14 grid.
    base = np.zeros((197, 768), np.float32)
    base[0] = 8
    base[1:, :2] = np.indices((14, 14)).reshape(2, -1).T
    positions = _fgaesq.positions(base, 2, 22)
    np.testing.assert_array_equal(positions[0], base[0])
    assert positions.shape == (45, 768)
    np.testing.assert_allclose(
        positions[[1, 12, 44], :2],
        [[2.787037, -0.091684], [2.787037, 6.736967], [9.5, 13.069658]],
        atol=1e-5,
    )


def test_fgaesq_preview_keeps_aspect_ratio_and_zero_pads_edge_tiles() -> None:
    h, w, tiles = _fgaesq.patches(Image.new("RGB", (352, 17), "red"))
    assert (h, w, tiles.shape) == (2, 22, (44, 768))
    last = tiles[-1].reshape(3, 16, 16)
    np.testing.assert_allclose(
        last[:, 0, 0], [1.930336, -1.752097, -1.480220], atol=1e-5
    )
    assert not last[:, 1:].any()
    assert _fgaesq.patches(Image.new("L", (1, 2)))[:2] == (22, 11)
