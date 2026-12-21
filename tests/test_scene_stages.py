"""Intermediate scene features can be cached and ranked without MLX."""

import base64
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from photo_score.inference.local import _fgaesq, scene_models, scene_stages
from photo_score.triage import stage_affinity


def _album(n: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(42)

    def rows(count: int, width: int) -> np.ndarray:
        x = rng.standard_normal((n, count, width), dtype=np.float32)
        if width == 768:
            x[:, -1, 512:] = 0  # Padded FGAesQ projection.
        x /= np.linalg.norm(x, axis=2, keepdims=True)
        return x.astype(np.float16)

    return rows(19, 1024), rows(10, 768)


def test_cache_preserves_each_half_precision_row() -> None:
    pe, fg = _album(1)
    record = scene_stages.Assessment.from_vectors(pe[0].astype(">f4"), fg[0])
    assert scene_stages.MODEL != scene_models.MODEL
    assert scene_stages.REVISION != scene_models.REVISION
    saved = scene_stages.Assessment.model_validate_json(record.model_dump_json())
    for actual, expected in zip(saved.vectors(), (pe[0], fg[0]), strict=True):
        assert actual.dtype == np.float16
        np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("index,field", [(0, "perception"), (1, "aesthetics")])
def test_cache_rejects_malformed_rows_and_encodings(index: int, field: str) -> None:
    pair = [a[0] for a in _album(1)]
    data = scene_stages.Assessment.from_vectors(*pair).model_dump()
    for bad in (0, 2, np.nan, np.inf):
        pair[index][-1] = 0
        pair[index][-1, 0] = bad
        with pytest.raises(ValueError, match="norm"):
            scene_stages.Assessment.from_vectors(*pair)
        encoded = base64.b64encode(pair[index].astype("<f2").tobytes()).decode()
        with pytest.raises(ValueError, match="norm"):
            scene_stages.Assessment.model_validate({**data, field: encoded})
    for bad in ("", "!" + data[field][1:], data[field][:-4]):
        with pytest.raises(ValueError):
            scene_stages.Assessment.model_validate({**data, field: bad})
    for invalid in (pair[index].T, pair[index].astype(object)):
        pair[index] = invalid
        with pytest.raises(ValueError, match="shape or type"):
            scene_stages.Assessment.from_vectors(*pair)


def test_projection_reads_only_three_fixed_raw_buffers(tmp_path: Path) -> None:
    path = tmp_path / "weights.pt"
    weight = np.arange(768, dtype="<f4")
    projection = np.arange(768 * 512, dtype="<f4").reshape(768, 512)
    with ZipFile(path, "w") as archive:
        archive.writestr("archive/data.pkl", b"unreadable metadata")
        archive.writestr("archive/data/155", weight.tobytes())
        archive.writestr("archive/data/156", (-weight).tobytes())
        archive.writestr("archive/data/0", projection.tobytes())
    result = _fgaesq.projection(path)
    np.testing.assert_array_equal(result["ln_post.weight"], weight)
    np.testing.assert_array_equal(result["ln_post.bias"], -weight)
    np.testing.assert_array_equal(result["proj"], projection)
    with ZipFile(path, "w") as archive:
        archive.writestr("archive/data/155", b"too short")
    with pytest.raises(ValueError, match="tensor size"):
        _fgaesq.projection(path)


def _dense_reference(stages: np.ndarray) -> np.ndarray:
    """Direct, unbatched training calculation with all pairwise similarities."""
    x = stages.astype(np.float32)
    x /= np.maximum(np.linalg.norm(x, axis=2, keepdims=True), 1e-7)
    centered = x - x.mean(axis=0)
    distance = np.linalg.norm(centered, axis=2)
    vectors = (centered / np.maximum(distance[:, :, None], 1e-7)).transpose(1, 0, 2)
    similarity = vectors @ vectors.transpose(0, 2, 1)
    for matrix in similarity:
        np.fill_diagonal(matrix, -2)
    best = similarity.max(axis=2)
    nearest = similarity.argmax(axis=2)
    exp = np.exp(8 * (similarity - best[:, :, None]))
    weights = exp / exp.sum(axis=2, keepdims=True)
    return np.vstack(
        [
            distance.T,
            best,
            np.diff(best, axis=0),
            (weights * similarity).sum(axis=2),
            weights.sum(axis=1),
            (weights**2).sum(axis=2),
            nearest[1:] != nearest[:-1],
            (weights * weights[:1]).sum(axis=2),
            (weights[1:] * weights[:-1]).sum(axis=2),
        ]
    ).T.copy()  # The fit standardized a row-major table in float32.


def test_all_stage_fields_match_dense_reference_across_batches() -> None:
    pe, fg = _album(129)
    pe.flags.writeable = fg.flags.writeable = False
    result = stage_affinity.fields(pe, fg)
    raw = np.column_stack([_dense_reference(pe), _dense_reference(fg)])
    expected = (raw - raw.mean(axis=0)) / np.maximum(raw.std(axis=0), 1e-7)
    assert result.dtype == np.float32
    assert result.shape == (129, 255)
    assert result.min() == -4 and result.max() == 4
    np.testing.assert_allclose(result, np.clip(expected, -4, 4), atol=1e-5)


def test_stage_fields_handle_empty_single_and_cancelled_albums() -> None:
    pe, fg = _album(1)
    assert stage_affinity.fields(pe[:0], fg[:0]).shape == (0, 255)
    np.testing.assert_array_equal(stage_affinity.fields(pe, fg), np.zeros((1, 255)))
    assert stage_affinity.fields(pe, fg, lambda: True) is None
    checks = iter((False, False, True))
    assert stage_affinity.fields(pe, fg, lambda: next(checks, True)) is None
    with pytest.raises(ValueError, match="shapes"):
        stage_affinity.fields(pe, fg[:0])
    with pytest.raises(ValueError, match="shapes"):
        stage_affinity.fields(pe[:, :-1], fg)
    fg[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="values"):
        stage_affinity.fields(pe, fg)


def test_stage_cache_uses_the_requested_order_and_fails_closed():
    pe, fg = _album(8)
    stages = {
        str(i): scene_stages.Assessment.from_vectors(a, b)
        for i, (a, b) in enumerate(zip(pe, fg, strict=True))
    }
    selected = [5, 4, 0, 6]
    actual = stage_affinity.from_cache(list(map(str, selected)), stages)
    np.testing.assert_array_equal(
        actual, stage_affinity.fields(pe[selected], fg[selected])
    )
    assert stage_affinity.from_cache(["missing"], stages, lambda: True) is None
    with pytest.raises(ValueError, match="Missing scene measurements"):
        stage_affinity.from_cache(["0", "missing"], stages)
