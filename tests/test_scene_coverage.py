"""Exercise the actual frozen ranker without installing any image encoders."""

from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")

from photo_score.inference.local import qwen_vision, scene_models  # noqa: E402
from photo_score.triage import coverage  # noqa: E402
from photo_score.triage.editor import siglip_priorities  # noqa: E402


def album(n, *, identical=False):
    rng = np.random.default_rng(42)

    def unit(width):
        x = rng.standard_normal(width, dtype=np.float32)
        return x / np.linalg.norm(x, axis=-1, keepdims=True)

    scores, vision, qwen, extra = {}, {}, {}, {}
    for i in range(n):
        k = f"{i:03}"
        if i and (identical or i == n - 1):
            for view in (scores, vision, qwen, extra):
                view[k] = view["000"]
            continue
        scores[k] = SimpleNamespace(
            score=rng.random(), vectors=lambda x=unit((3, 1152)): x
        )
        vision[k] = SimpleNamespace(
            people=rng.random(), vector=lambda x=unit(768): x, second=None
        )
        qwen[k] = qwen_vision.Assessment.from_vectors(unit((3, 2048)))
        extra[k] = scene_models.Assessment.from_vectors(unit(1024), unit(768))
    return dict(assessments=scores, scenes=vision, qwen=qwen), extra


@pytest.mark.parametrize("size", [0, 1, 2, 5, 13, 14, 15, 16, 20, 100, 168])
def test_preserves_short_edit_and_links_bursts_in_final_order(size):
    inputs, extra = album(size)
    before = list(siglip_priorities(**inputs))
    links = {}
    scores = siglip_priorities(**inputs, scene_features=extra, alternatives=links)
    after = list(scores)
    limit = max(1, size * 15 // 100)
    assert sorted(after) == sorted(extra)
    assert list(scores.values()) == list(range(size, 0, -1))
    assert before[:limit] == after[:limit]
    if size >= 100:
        assert set(after[:30]) != set(before[:30])
    if size > 1:
        a, b = sorted(("000", f"{size - 1:03}"), key=after.index)
        assert links == {b: a}


def test_constant_fields_and_exact_ties_are_stable():
    inputs, extra = album(35, identical=True)
    links = {}
    scores = siglip_priorities(**inputs, scene_features=extra, alternatives=links)
    assert len(scores) == 35 and np.isfinite(list(scores.values())).all()
    assert len(links) == 34 and set(links.values()) == {next(iter(scores))}
    reversed_inputs = {k: dict(reversed(v.items())) for k, v in inputs.items()}
    assert scores == siglip_priorities(**reversed_inputs, scene_features=extra)


def test_changes_in_batch_size_preserve_the_order(monkeypatch):
    inputs, extra = album(100)
    scores = siglip_priorities(**inputs, scene_features=extra)
    for step in (1, 100):
        monkeypatch.setattr(coverage, "_BATCH", step)
        assert scores == siglip_priorities(**inputs, scene_features=extra)


def test_cancel_inside_network_does_not_publish_a_partial_edit(monkeypatch):
    inputs, extra = album(45)
    links = {"earlier": "folder"}
    started = False
    original = coverage._attention

    def stop_inside(*args):
        nonlocal started
        started = True
        return original(*args)

    monkeypatch.setattr(coverage, "_attention", stop_inside)
    assert not siglip_priorities(
        **inputs, scene_features=extra, alternatives=links, cancelled=lambda: started
    )
    assert started and links == {"earlier": "folder"}


def test_complete_views_are_required():
    inputs, extra = album(12)
    with pytest.raises(ValueError, match="Qwen"):
        siglip_priorities(**(inputs | {"qwen": None}), scene_features=extra)
    extra.popitem()
    with pytest.raises(ValueError, match="every candidate"):
        siglip_priorities(**inputs, scene_features=extra)


def test_rejects_bad_calibration(tmp_path):
    weights = coverage.load()
    file = tmp_path / "weights.npz"
    for corruption in (
        {"image": weights["image"][:1]},
        {"linear": weights["linear"] * np.nan},
        {"counts": weights["counts"] + 1},
        {"sd": np.zeros_like(weights["sd"])},
    ):
        np.savez(file, **(weights | corruption))
        with pytest.raises(ValueError, match="scene coverage"):
            coverage.load(file)


def test_joint_edit_reuses_coverage_measurements_and_relinks_after_search(monkeypatch):
    from photo_score.triage import opening_ensemble as ensemble, second_pass

    inputs, extra = album(100)
    keys = sorted(extra)
    args = dict(keys=keys, scene_features=extra, cancelled=None, **inputs)
    initial = list(second_pass.priorities(**args, alternatives=None))
    rows = [keys.index(k) for k in initial]
    keep = [i for i in rows[5:30] if i not in (0, 99)][:5]
    lead = np.zeros(len(keys))
    lead[keep] = np.arange(20, 25)
    calls = []

    def and_check(w, ref, images, similarities, hints, cancelled):
        assert ref is coverage.load()
        assert images.shape == (100, 7808)
        assert similarities.shape == (4, 100, 100)
        assert hints.shape == (100, 66)
        np.testing.assert_allclose(similarities[:, 0, -1], 1.0)
        assert np.isfinite(images).all()
        calls.append(True)
        return np.tile(lead, (9, 1))

    monkeypatch.setattr(ensemble, "families", and_check)
    monkeypatch.setattr(
        ensemble.stage_affinity,
        "from_cache",
        lambda ids, stages, stop: np.zeros((len(ids), 255), np.float32),
    )
    w = {"base_linear": np.zeros(453), "stage_linear": np.zeros((708, 3))}
    candidate = ensemble.Opening(w, {})
    links = {}
    result = second_pass.priorities(**args, alternatives=links, opening=candidate)
    selected = list(result)
    assert calls == [True]
    assert set(selected[:5]) == {keys[i] for i in keep}
    assert sorted(selected[:30]) == sorted(initial[:30])
    assert selected[30:] == initial[30:]
    a, b = sorted((keys[0], keys[-1]), key=selected.index)
    assert links == {b: a}
    assert list(result.values()) == list(range(100, 0, -1))
    assert list(second_pass.priorities(**args, alternatives=None)) == initial


def test_joint_edit_needs_scene_coverage_and_never_uses_partial_scores(monkeypatch):
    from photo_score.triage import opening_ensemble as ensemble, second_pass

    candidate = ensemble.Opening({}, {})
    for n in (19, 20):
        inputs, extra = album(n)
        args = dict(keys=sorted(extra), alternatives=None, cancelled=None, **inputs)
        with pytest.raises(ValueError, match="requires scene coverage"):
            second_pass.priorities(**args, opening=candidate)
        if n == 19:
            assert second_pass.priorities(
                **args, scene_features=extra, opening=candidate
            ) == second_pass.priorities(**args, scene_features=extra)
            continue
        with pytest.raises(ValueError, match="Missing scene measurements"):
            second_pass.priorities(**args, scene_features=extra, opening=candidate)
        progress = []

        def stop(keys, stages, cancelled):
            progress.append("stopped")
            assert cancelled()
            return None

        monkeypatch.setattr(ensemble.stage_affinity, "from_cache", stop)
        links = {"existing": "other"}
        args.update(cancelled=lambda: bool(progress), alternatives=links)
        assert (
            second_pass.priorities(**args, scene_features=extra, opening=candidate)
            == {}
        )
        assert progress and links == {"existing": "other"}
