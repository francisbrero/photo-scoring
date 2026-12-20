"""Reproduce the scene fit on small inputs, without reading any photographs."""

import hashlib
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from evals.selection import fit_coverage as fit, shortlist  # noqa: E402


def test_training_votes_use_only_ballots_that_reached_each_budget():
    inputs = fit.ballots()
    prior = shortlist.targets()
    assert len(inputs) == 429
    assert inputs.keys() == prior.keys() and "ams" not in inputs
    for key, row in inputs.items():
        assert row.targets.shape == (100, 3)
        assert np.allclose(row.targets.sum(axis=0), [5, 10, 30])
        assert np.allclose(row.targets[:, 0], prior[key][:, 0])
        assert np.allclose(row.targets[:, 1] ** 2, prior[key][:, 1])

    # The original ten-photo edits cannot vote at thirty. The supplement
    # already includes its primary and repeat edits in the two longer rows.
    sheets = fit.mosaic.choices()
    for key in ("dev-01", "u001", "v001"):
        ballots = list(inputs[key].extended)
        if key in sheets:
            ballots.append(sheets[key]["sheet"])
        expected = np.bincount(np.array(ballots).ravel() - 1, minlength=100)
        assert np.allclose(expected / len(ballots), inputs[key].targets[:, 2])


def test_lexicon_preserves_both_prompts_for_each_subject_and_style():
    prompts = fit.concepts.prompts()
    assert len(set(prompts)) == len(prompts) == 1582
    assert hashlib.sha256("\n".join(prompts).encode()).hexdigest() == (
        "6077ad6c0cd3ea0e5bf363e19eda389784579ce99dff53e208f154ee1c597cdf"
    )
    text = fit.concepts.read()
    assert set(text) == {"concepts", "counts", "temperature"}
    assert text["counts"][:16].sum() == 566
    assert text["counts"][16:].sum() == 225
    x = np.repeat(text["concepts"], 2, axis=0)
    rebuilt = fit.concepts.directions(x, float(text["temperature"]))
    assert np.allclose(rebuilt["concepts"], text["concepts"])
    x[1] = -x[0]
    with pytest.raises(ValueError, match="direction"):
        fit.concepts.directions(x, 1.0)


def test_refuse_substituted_text_checkpoint_before_loading_dependencies(tmp_path):
    (tmp_path / "open_clip_model.safetensors").write_bytes(b"bad")
    with pytest.raises(ValueError, match="digest"):
        fit.concepts.encode(tmp_path)


def test_scene_projection_has_the_same_choice_objective_as_original_fit():
    rng = np.random.default_rng(42)
    x = rng.normal(size=(4, 100, 7)).astype(np.float32)
    selections = [[1, 23, 6, 82, 10], [0, 40, 4, 64, 21]]
    steps = [fit.fit_editor._steps(row[:, 1:3], row[:, 3:5], selections) for row in x]
    baseline = fit.fit_editor.coefficients(
        [(row, *terms) for row, terms in zip(x, steps, strict=True)]
    )
    selected, masks, costs, weights = [np.stack(column) for column in zip(*steps)]
    result = fit._project(x[:, :, 0], x[:, :, 1:], selected, masks, costs, weights[:1])
    np.testing.assert_allclose(result, baseline, atol=2e-4)


def test_preconditioned_columns_agree_with_separate_readouts():
    rng = np.random.default_rng(26)
    x = rng.normal(size=(6, 100, 20))
    y = np.zeros((6, 100))
    y[:, :5], y[:, 5:15] = 1, 0.5
    np.testing.assert_allclose(
        fit.calibrate(x, y), fit.fit_visual.calibrate(x, y), atol=2e-5
    )
    y[0, 15] = 1
    with pytest.raises(ValueError, match="two ten"):
        fit.calibrate(x, y)


def test_quarter_votes_require_the_extra_edits_comparison():
    rng = np.random.default_rng(42)
    fields = rng.normal(size=(4, 100, 8))
    y = np.zeros((4, 100))
    y[:, :10] = 1
    expected = fit.calibrate(fields, y)
    mixed = fit.calibrate(fields, y, allow_four_edits=True)
    np.testing.assert_array_equal(mixed, expected)
    y[0, 9:11] = 0.25, 0.75
    with pytest.raises(ValueError, match="two ten"):
        fit.calibrate(fields, y)
    result = fit.calibrate(fields, y, allow_four_edits=True)
    assert np.isfinite(result).all() and not np.allclose(result, expected)
    y[0, 9:11] = 0.2, 0.8
    with pytest.raises(ValueError, match="two or four"):
        fit.calibrate(fields, y, allow_four_edits=True)


def test_nested_projections_exclude_both_region_folds_and_pilot(monkeypatch):
    labels = fit.ballots()
    groups = (
        fit.supplement.VALIDATION_FOLDS
        | fit.supplement.folds(fit.supplement.manifest())
        | fit.supplement.folds(fit.scale.manifest())
    )
    data = {k: SimpleNamespace(fold=i) for k, i in groups.items()}
    monkeypatch.setattr(fit.fit_contenders, "development", lambda **kw: data)
    monkeypatch.setattr(fit, "ballots", lambda: labels)
    monkeypatch.setattr(fit, "images", lambda rows: dict.fromkeys(rows))
    monkeypatch.setattr(fit, "_costs", lambda *args: None)
    monkeypatch.setattr(fit.fit_visual, "projections", lambda rows, group: group)
    monkeypatch.setattr(fit, "projections", lambda train, *args: set(train))

    for holdout in (None, 2):
        study = fit.Study.prepare([holdout], {})
        for inner in range(5):
            excluded = frozenset([inner] if holdout is None else [inner, holdout])
            assert study.base[excluded] == excluded
            assert study.extra[excluded] == {
                k for k, group in groups.items() if group not in excluded and k != "ams"
            }
        if holdout is None:
            assert study.extra[frozenset()] == labels.keys()


def test_save_keeps_existing_files_and_rejects_bad_models(tmp_path):
    path = tmp_path / "learned.npz"
    with pytest.raises(ValueError, match="weights"):
        fit.save(path, {"bad": np.zeros(2)})
    assert not path.exists()
    path.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        fit.run(path)
    assert path.read_bytes() == b"existing"


def test_cpu_network_matches_the_inference_equations():
    mx = pytest.importorskip("mlx.core")
    from evals.selection import fit_coverage_network as net

    rng = np.random.default_rng(42)
    views = [
        fit.coverage._unit(rng.standard_normal((12, 8), dtype=np.float32))
        for _ in range(4)
    ]
    sim = np.stack([fit.coverage._round(x @ x.T) for x in views])
    x = np.hstack(views)
    hints = rng.standard_normal((12, 16), dtype=np.float32)
    with mx.stream(mx.cpu):
        w = net._initialize(rng, x.shape[-1], hints.shape[-1])
        actual = np.asarray(
            net.scores(w, *(mx.array(a[None]) for a in (x, sim, hints)))
        )
        weights = {k: np.asarray(v) for k, v in w.items()}
    state = x @ weights["image"] + hints @ weights["hints"] + weights["offset"]
    expected = fit.coverage._attention(weights, state, views, None)
    np.testing.assert_allclose(actual[0], expected, atol=2e-6)


def test_cpu_training_is_repeatable_across_partial_batches():
    mx = pytest.importorskip("mlx.core")
    from evals.selection import fit_coverage_network as net

    rng = np.random.default_rng(11)
    images = rng.normal(size=(13, 8, 24)).astype(np.float16)
    sims = rng.random((13, 4, 8, 8)).astype(np.float16)
    hints = rng.standard_normal((13, 8, 10), dtype=np.float32)
    votes = rng.random((13, 8, 3), dtype=np.float32)
    with mx.stream(mx.cpu):
        a, b, c = [
            net._train(images, sims, hints, votes, seed, epochs=2)
            for seed in (12, 12, 280)
        ]
    assert all(np.isfinite(v).all() and np.array_equal(v, b[k]) for k, v in a.items())
    assert not np.array_equal(a["image"], c["image"])


def test_fitted_archive_can_rank_without_training_inputs(tmp_path, monkeypatch):
    pytest.importorskip("mlx.core")
    rng = np.random.default_rng(42)
    sample = fit.Example(
        SimpleNamespace(ids=list(range(100))),
        {"primary": list(range(1, 11)), "repeat": list(range(6, 16))},
        (),
        3,
    )
    train = fit.Ballot(
        (list(range(1, 31)), list(range(6, 36))),
        np.column_stack([np.arange(100) < n for n in (5, 10, 30)]).astype(np.float32),
    )
    core = rng.normal(size=(100, 381))
    core[:, 5:7] = rng.random((100, 2))
    views = [
        fit.coverage._unit(rng.standard_normal((100, d), dtype=np.float32))
        for d in (1152, 768, 2048, 2048, 1024, 768)
    ]
    coeff = (rng.normal(size=1025), rng.normal(size=769))
    held = SimpleNamespace(fold=1)
    study = fit.Study(
        data={"ams": sample, "dev": sample, "other": held},
        source={},
        edits={"dev": train},
        text=fit.concepts.read(),
        base={},
        extra={frozenset({1, 3}): coeff, frozenset({1}): coeff},
    )

    def inputs(key, group):
        assert key == "dev" and group == {1, 3}
        return core, views

    monkeypatch.setattr(study, "inputs", inputs)
    path = tmp_path / "learned.npz"
    fit.save(path, study.fit(1))
    w = fit.coverage.load(path)
    scores, topics = fit.coverage.evaluate(w, np.zeros(100), core, views)
    order = fit.coverage.order(list(range(15)), scores, topics, *views[:2])
    assert sorted(order) == list(range(100))
    assert order[:15] == list(range(15))
