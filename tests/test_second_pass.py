"""Exercise the local ranking without optional inference or fitting packages."""

from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest

from photo_score.triage import opening, second_pass
from photo_score.triage.editor import siglip_priorities


def _photos(n):
    rng = np.random.default_rng(143)
    images, scenes = {}, {}
    for i in range(n):

        def unit(size):
            row = rng.normal(size=size)
            return row / np.linalg.norm(row)

        key = f"img-{i:03}"
        blocks = tuple(unit(1152) for _ in range(3))
        images[key] = SimpleNamespace(score=rng.random(), vectors=lambda b=blocks: b)
        scenes[key] = SimpleNamespace(
            vector=lambda v=unit(768): v, second=None, people=rng.random()
        )
    return images, scenes


def test_second_pass_uses_the_locked_numeric_archive():
    digest = sha256(second_pass.WEIGHTS.read_bytes()).hexdigest()
    assert digest == "ba891fd2395168d3eb891ea17ba3abf04cdb6129fe2fc5c2b833c2b5cb7ad31e"
    digest = sha256(second_pass.OPENING_WEIGHTS.read_bytes()).hexdigest()
    assert digest == "c0c54c0f144a0fe091a75d1f9ccc1a2099b662781aa4b9c13d7bc44b954e65b7"


@pytest.mark.parametrize("n", [1, 2, 3, 5, 15, 16, 63, 64, 65, 168])
def test_scores_every_frame_once_at_any_folder_size(n):
    images, scenes = _photos(n)
    priorities = siglip_priorities(images, scenes)
    assert priorities.keys() == images.keys()
    assert list(priorities.values()) == list(range(n, 0, -1))
    assert siglip_priorities(dict(reversed(images.items())), scenes) == priorities


def test_block_size_does_not_change_the_result(monkeypatch):
    images, scenes = _photos(116)
    priorities = siglip_priorities(images, scenes)
    monkeypatch.setattr(second_pass, "_BATCH", 13)
    assert siglip_priorities(images, scenes) == priorities


def test_symmetric_pictures_get_stable_ties_and_alternatives():
    images, scenes = _photos(1)
    image = next(iter(images.values()))
    scene = next(iter(scenes.values()))
    ids = ["d", "b", "c", "a"]
    alternatives = {}
    order = siglip_priorities(
        dict.fromkeys(ids, image), dict.fromkeys(ids, scene), alternatives=alternatives
    )
    assert list(order) == sorted(ids)
    assert alternatives == {"b": "a", "c": "a", "d": "a"}
    assert second_pass._percentiles(np.array([1, 2, 2, 3])).tolist() == [
        25,
        62.5,
        62.5,
        100,
    ]


def test_can_cancel_during_projection_or_rival_comparison():
    images, scenes = _photos(20)
    for count in (23, 28, 31):
        checks = iter([False] * count + [True])
        assert siglip_priorities(images, scenes, cancelled=lambda: next(checks)) == {}


def test_incomplete_weights_fail_closed(monkeypatch, tmp_path):
    file = tmp_path / "weights.npz"
    with np.load(second_pass.WEIGHTS, allow_pickle=False) as archive:
        values = dict(archive)
    values["basis"] = values["basis"][:, :-1]
    np.savez(file, **values)
    monkeypatch.setattr(second_pass, "WEIGHTS", file)
    second_pass._model.cache_clear()
    with pytest.raises(ValueError, match="weights"):
        second_pass._model()


def test_invalid_opening_weights_fail_closed(monkeypatch, tmp_path):
    file = tmp_path / "weights.npz"
    with np.load(second_pass.OPENING_WEIGHTS, allow_pickle=False) as archive:
        values = dict(archive)
    values["readout"][0, 0] = np.nan
    np.savez(file, **values)
    monkeypatch.setattr(second_pass, "OPENING_WEIGHTS", file)
    second_pass._opening_model.cache_clear()
    with pytest.raises(ValueError, match="weights"):
        second_pass._opening_model()


@pytest.mark.parametrize("n", [1, 2, 13, 14, 20, 65, 168])
def test_combined_edit_only_reorders_the_first_fifteen_percent(n, monkeypatch):
    images, scenes = _photos(n)
    rng = np.random.default_rng(16)
    rows = rng.standard_normal((n, 3, 2048), dtype=np.float32)
    rows /= np.linalg.norm(rows, axis=2, keepdims=True)
    qwen = {
        key: SimpleNamespace(vectors=lambda j=i: rows[j])
        for i, key in enumerate(images)
    }
    results = siglip_priorities(images, scenes, qwen=qwen)
    assert results.keys() == images.keys()
    assert list(results.values()) == list(range(n, 0, -1))
    assert (
        siglip_priorities(dict(reversed(images.items())), scenes, qwen=qwen) == results
    )
    original = []

    def unmodified(order, limit, *args):
        assert limit == n * 15 // 100
        original.extend(order)
        return order

    monkeypatch.setattr(second_pass, "refine", unmodified)
    before = list(siglip_priorities(images, scenes, qwen=qwen))
    assert bool(original) == (n >= 14)
    limit = n * 15 // 100
    assert set(before[:limit]) == set(list(results)[:limit])
    assert before[limit:] == list(results)[limit:]


def test_revised_order_links_only_to_the_first_earlier_burst_match():
    keys = list("abcdef")
    vectors = np.array([[1, 0], [1, 0], [0.88, 0], [0, 1], [0, 1], [0.88, 0]])
    scenes = {
        k: SimpleNamespace(second=t)
        for k, t in zip(keys, [0, 0, 30, None, None, 31], strict=True)
    }
    before = {"b": "a", "c": "a", "e": "d"}
    assert opening.relink(keys, [1, 0], vectors, scenes, before, None) == {
        "a": "b",
        "c": "b",
        "e": "d",
    }
    assert opening.relink(keys, [1, 0], vectors, scenes, before, lambda: True) is None


def test_cancelling_the_opening_does_not_publish_stale_alternatives(monkeypatch):
    images, scenes = _photos(20)
    scenes["img-001"] = scenes["img-000"]
    qwen = dict.fromkeys(images, SimpleNamespace(vectors=lambda: np.eye(3, 2048)))
    alternatives = {}
    cancel = False

    def stop_after_base_order(*args):
        nonlocal cancel
        cancel = True
        return opening.refine(*args)

    monkeypatch.setattr(second_pass, "refine", stop_after_base_order)
    result = siglip_priorities(
        images, scenes, qwen=qwen, alternatives=alternatives, cancelled=lambda: cancel
    )
    assert cancel and result == {}
    assert alternatives == {}
