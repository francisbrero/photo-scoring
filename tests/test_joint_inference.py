"""The prospectively frozen edit fails closed on any inconsistent feature."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

np = pytest.importorskip("numpy")

from evals.selection import joint_inference as run  # noqa: E402
from photo_score.inference.local import scene_models, scene_stages  # noqa: E402
from photo_score.storage.cache import Cache  # noqa: E402
from photo_score.storage.models import ImageRecord, PhotoChangedError  # noqa: E402


@pytest.fixture
def case(tmp_path):
    p = tmp_path / "a.png"
    Image.new("RGB", (32, 24)).save(p)
    record = ImageRecord(
        image_id="a" * 64, file_path=p, relative_path=p.name, filename=p.name
    )
    record.track_source(p.stat())
    cache = Cache(tmp_path / "local.db")

    def unit(shape):
        arr = np.zeros(shape, np.float32)
        arr[..., 0] = 1
        return arr

    output = (
        unit(1024),
        unit(768),
        unit(scene_stages.PE_SHAPE),
        unit(scene_stages.FG_SHAPE),
    )
    model = Mock()
    model.encoder.encode_with_stages.return_value = output
    return record, cache, model


def test_cold_then_saved_stages_without_encoder(case):
    p, cache, model = case
    assert not run.scene_prediction(p, cache, model)
    assert run.scene_prediction(p, cache, model)
    model.encoder.encode_with_stages.assert_called_once()
    model.load.assert_called_once()
    assert run._stages(p.image_id, cache).vectors()[1].shape == scene_stages.FG_SHAPE


@pytest.mark.parametrize("existing", ["scene", "stage"])
def test_warm_measurements_must_match(case, existing):
    p, cache, model = case
    a, b, c, d = model.encoder.encode_with_stages.return_value
    if existing == "scene":
        module = scene_models
        old = module.Assessment.from_vectors(a, -b)
    else:
        module = scene_stages
        old = module.Assessment.from_vectors(-c, d)
    pair = (module.MODEL, module.REVISION)
    cache.store_inference(p.image_id, *pair, old.model_dump())
    with pytest.raises(ValueError, match="changed"):
        run.scene_prediction(p, cache, model)
    assert cache.get_inference(p.image_id, *pair).raw_response == old.model_dump()
    other = scene_stages if existing == "scene" else scene_models
    assert cache.get_inference(p.image_id, other.MODEL, other.REVISION) is None


def test_changed_photo_does_not_store_measurements(case):
    p, cache, model = case

    def changed(image):
        p.file_path.write_bytes(b"replaced")
        return model.encoder.encode_with_stages.return_value

    model.encoder.encode_with_stages.side_effect = changed
    with pytest.raises(PhotoChangedError):
        run.scene_prediction(p, cache, model)
    assert run._stages(p.image_id, cache) is None


def test_frozen_bytes_before_measurements(case, tmp_path):
    p, cache, model = case
    bad = tmp_path / "other.npz"
    bad.write_bytes(b"new")
    with pytest.raises(ValueError, match="frozen"):
        run.orders({"trip": [p]}, cache, bad, saved_only=False)


def test_close_pairs_strict_and_symmetric():
    vision = np.eye(6)
    pooled = np.eye(6)
    vision[1, 0] = 0.8
    vision[3, 2] = 0.81
    pooled[4, 0] = 1.7
    vision[5, 0] = 1
    assert run.close_pairs([5, 4, 3, 1, 2, 6], pooled, vision) == [[1, 5], [3, 4]]


def test_ranking_rejects_bad_size_or_missing_measurements(tmp_path):
    cache = Cache(tmp_path / "a.db")
    records = [SimpleNamespace(image_id=str(i)) for i in range(100)]
    with pytest.raises(ValueError, match="distinct"):
        run._album(records[:-1], cache, {}, {})
    with pytest.raises(ValueError, match="Incomplete"):
        run._album(records, cache, {}, {})
