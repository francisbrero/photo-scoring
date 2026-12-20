"""Small synthetic checks for the follow-up study. No photos or model downloads."""

from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from evals.selection import contenders, fit_contenders  # noqa: E402


@pytest.fixture
def views():
    rng = np.random.default_rng(42)
    pooled, early, late = contenders.unit(rng.normal(size=(300, 1152))).reshape(
        3, 100, -1
    )
    vision = contenders.unit(rng.normal(size=(100, 768)))
    return [pooled, early, late, vision]


@pytest.fixture
def example(views):
    pooled, early, late, vision = views
    rng = np.random.default_rng(26)
    images = {}
    scenes = {}
    for i in range(100):
        key = f"{i:03}"
        images[key] = SimpleNamespace(
            score=rng.random(), vectors=lambda j=i: (pooled[j], early[j], late[j])
        )
        scenes[key] = SimpleNamespace(people=rng.random(), vector=lambda j=i: vision[j])
    edits = {"primary": list(range(1, 11)), "repeat": list(range(6, 16))}
    broad = list(range(100, 70, -1))
    steps = fit_contenders._choices(images, scenes, edits, broad)
    album = contenders.Album.from_cache(dict(reversed(images.items())), scenes)
    return fit_contenders.Example(album, edits, steps, 2)


def test_offline_app_reproduces_the_frozen_study(example, views):
    from photo_score.triage import second_pass

    album = example.album
    model = contenders.Model.load(second_pass.WEIGHTS)
    assert model.basis.shape == (128, 4224)
    hidden = album.directions() @ model.basis.T
    logits = album.design @ model.linear + (hidden**2) @ model.signs
    first = contenders.standard(
        0.8 * album.adjusted(logits) + 0.2 * contenders.standard(logits)
    )
    second = contenders.standard(
        album.context(model.wide, model.original) @ model.calibration
    )
    expected = (first + second) / 2
    scores = second_pass._scores(views, album.quality, album.people, None)
    np.testing.assert_allclose(scores, expected, atol=1e-10)
    assert album.rank(scores, 0.4) == model.order(album)


def test_numpy_two_encoder_ranking_reproduces_the_locked_research_model(example, views):
    from evals.selection.visual_edit import VisualEdit
    from photo_score.triage import second_pass

    album = example.album
    model = VisualEdit.load(second_pass.VISUAL_WEIGHTS)
    vectors = np.random.default_rng(42).standard_normal(
        (100, 3, 2048), dtype=np.float32
    )
    vectors /= np.linalg.norm(vectors, axis=-1, keepdims=True)
    scores = second_pass._scores(
        views, album.quality, album.people, None, list(np.moveaxis(vectors, 1, 0))
    )
    np.testing.assert_allclose(scores, model.scores(album, vectors), atol=1e-5)
    assert album.rank(scores, 0.4) == model.order(album, vectors)


def test_combined_edit_reproduces_the_locked_opening_and_full_order(example, views):
    from evals.selection.fit_opening import Opening
    from evals.selection.visual_edit import VisualEdit
    from photo_score.triage import second_pass
    from photo_score.triage.editor import siglip_priorities

    album = example.album
    baseline = VisualEdit.load(second_pass.VISUAL_WEIGHTS)
    opening = Opening.load(second_pass.OPENING_WEIGHTS)
    vectors = np.random.default_rng(42).standard_normal(
        (100, 3, 2048), dtype=np.float32
    )
    vectors /= np.linalg.norm(vectors, axis=-1, keepdims=True)
    before = baseline.order(album, vectors)
    expected = opening.order(album, vectors, before)
    assert expected[:5] != before[:5]
    estimates = second_pass._estimates(
        second_pass._opening_model(),
        views,
        album.quality,
        album.people,
        None,
        list(np.moveaxis(vectors, 1, 0)),
    )
    np.testing.assert_allclose(
        estimates[1], opening.describe(album, vectors) @ opening.readout, atol=1e-5
    )

    images, scenes, qwen = {}, {}, {}
    for i, key in enumerate(album.ids):
        images[key] = SimpleNamespace(
            score=album.quality[i], vectors=lambda j=i: tuple(v[j] for v in views[:3])
        )
        scenes[key] = SimpleNamespace(
            people=album.people[i], vector=lambda j=i: views[3][j]
        )
        qwen[key] = SimpleNamespace(vectors=lambda j=i: vectors[j])
    assert list(siglip_priorities(images, scenes, qwen=qwen)) == expected


def test_later_choices_condition_on_the_first_ten_without_labeling_them_again(example):
    chosen, mask, _, weight = example.steps
    assert np.argmax(chosen, axis=1).tolist() == [
        *range(10),
        *range(5, 15),
        *range(89, 69, -1),
    ]
    assert mask[20].sum() == 10 and mask[20, 90:].all()
    assert mask[-1].sum() == 29
    assert weight.ravel().tolist() == ([0.5] * 5 + [0.4] * 5) * 2 + [0.5] * 20
    assert example.sample(extended=False)[1].shape == (20, 100)
    assert example.sample(extended=True)[1].shape == (40, 100)
    assert example.targets().tolist() == [0.5] * 5 + [1.0] * 5 + [0.5] * 5 + [0.0] * 85


def test_hold_out_every_edit_of_a_trip_and_never_fit_amsterdam(example):
    data = {"ams": example, "x": example}
    assert fit_contenders.training(data, {2}) == []
    assert fit_contenders.training(data, {0, 1}) == [example]


def test_kernel_preserves_normalized_similarity_and_quadratic_terms():
    rng = np.random.default_rng(34)
    x = rng.normal(size=(8, 5))
    u = contenders.unit(x)
    factor = fit_contenders._factor(x, u)
    expected = x @ x.T + 5.0 * (u @ u.T) ** 2 + 0.0001 * np.eye(len(x))
    np.testing.assert_allclose(factor @ factor.T, expected, atol=1e-8)


def test_context_and_saved_model_need_only_visual_information(example, tmp_path):
    a = example.album
    assert a.ids == sorted(a.ids)
    u = a.directions()
    np.testing.assert_allclose(np.linalg.norm(u, axis=1), 1)
    rng = np.random.default_rng(35)
    old, wide, linear = rng.normal(size=(3, a.design.shape[1]))
    x = a.context(wide, old)
    assert x.shape == (100, 212) and np.isfinite(x).all()
    calibration = fit_contenders.calibrate(x, example.targets())
    model = contenders.Model(
        old, wide, linear, u[:4].astype("f2"), np.ones(4), calibration
    )
    expected = model.order(a)
    assert sorted(expected) == a.ids
    dest = tmp_path / "model.npz"
    model.save(dest)
    with pytest.raises(FileExistsError):
        model.save(dest)
    assert contenders.Model.load(dest).order(a) == expected
    with pytest.raises(ValueError, match="100 complete"):
        contenders.Album.from_cache({}, {})
