"""Synthetic checks for the development-only preference study."""

import base64
from types import SimpleNamespace

import pytest

from evals.selection import history, profile
from evals.selection import personalization as study
from photo_score.inference.local import curator
from photo_score.storage.cache import Cache


@pytest.fixture
def np():
    return pytest.importorskip("numpy", reason="Run with --extra curator.")


def test_profile_freezes_every_control_before_access_to_later_picks(
    np, tmp_path, monkeypatch
):
    seen = []

    def labels(root, study):
        seen.append(study)
        assert study == "prior"
        return {"old": ["old7", "old9"]}

    def project(root, name, photos, score):
        keys = [name + str(i) for i in range(10)]
        x = np.zeros((10, 6))
        x[:, 2] = np.arange(10) / 10
        scores = dict.fromkeys(keys, 1)
        return profile.Project(keys, x, scores, scores)

    past, later = project(None, "old", [], False), project(None, "new", [], False)
    with pytest.raises(ValueError, match="distinct"):
        profile.orders(past, ["old1"], past)
    with pytest.raises(ValueError, match="distinct"):
        profile.orders(past, ["old1", "old1"], later)
    predictions = profile.orders(past, ["old7", "old9"], later)
    assert predictions["Profile"] == later.ids[::-1]
    assert predictions[history.BLEND] == later.ids
    assert len(predictions["shuffled"]) == 999
    assert all(sorted(row) == later.ids for row in predictions["shuffled"])
    result = profile.assess(
        {"a": predictions, "b": predictions}, {"a": ["new9"], "b": ["new9"]}
    )
    assert result["projects"]["a"]["Profile"]["hits"] == 1
    assert set(result["pooled_shuffles"]["histogram"]) == {0, 2}

    monkeypatch.setattr(profile, "HISTORY", {"new": ("prior", "old")})
    monkeypatch.setattr(profile, "project", project)
    monkeypatch.setattr(
        profile,
        "inputs",
        lambda root, study: {"old" if study == "prior" else "new": []},
    )
    monkeypatch.setattr(profile, "answers", labels)
    frozen = profile.run(tmp_path, freeze=True)
    assert frozen == {"new": profile.commitment(predictions)}
    assert seen == ["prior"]
    with pytest.raises(ValueError, match="frozen"):
        profile.run(tmp_path, freeze=False)
    assert seen == ["prior", "prior"]


def test_history_cannot_see_the_later_choices_before_commitment(
    np, tmp_path, monkeypatch
):
    def fake_cache(root, study_name, project, *, score):
        prefix = {"old": "a", "new": "b"}[project]
        # A constant column and several pairs of ties must remain finite.
        return {
            key: {
                f"{prefix}{i}": (0 if key == history.BLEND else i // 2)
                for i in range(10)
            }
            for key in (*history.RATINGS, history.BLEND)
        }

    calls = []

    def labels(root, study_name):
        calls.append(study_name)
        if study_name == "prior":
            return {"old": ["a8", "a9"]}
        return {"new": ["b8"]}

    monkeypatch.setattr(history, "cached", fake_cache)
    monkeypatch.setattr(history, "answers", labels)
    args = ("prior/old", tmp_path, "later/new", tmp_path)
    frozen = history.run(*args, score=False, freeze=True)
    assert calls == ["prior"]
    measured = history.run(*args, score=False, freeze=False)
    assert calls == ["prior", "prior", "later"]
    assert frozen["commitment"] == measured["commitment"]
    assert measured["History"]["budget"] == 3
    assert measured["History"]["hits"] == 1
    assert measured[history.BLEND]["hits"] == 0
    assert sum(measured["shuffled"]["histogram"].values()) == 999
    with pytest.raises(ValueError, match="separate"):
        history.run(
            "prior/old", tmp_path, "later/old", tmp_path, score=False, freeze=True
        )


def test_history_rejects_an_incomplete_prior_without_reducing_the_pool(
    np, tmp_path, monkeypatch
):
    monkeypatch.setattr(history, "inputs", lambda *args: {"old": [object()]})
    monkeypatch.setattr(history, "saved_scores", lambda *args: [])
    Cache(tmp_path / "eval.db")
    with pytest.raises(ValueError, match="missing predictions"):
        history.cached(tmp_path, "prior", "old")


def test_rejects_unknown_owners_and_missing_cache_before_loading_inputs(tmp_path):
    with pytest.raises(ValueError, match="eval.db"):
        study.study(tmp_path)
    assert not (tmp_path / "eval.db").exists()
    with pytest.raises(ValueError, match="development album"):
        study.load_dev(tmp_path, Cache(tmp_path / "eval.db"), "another", "curator")


def test_cache_requires_current_normalized_vectors(np, tmp_path, monkeypatch):
    album = study.albums("dev")[0]
    cache = Cache(tmp_path / "eval.db")
    photo = SimpleNamespace(image_id="a")
    monkeypatch.setattr(study, "records", lambda *_: [photo])
    monkeypatch.setattr(study, "references", lambda *_: {"a": 5})
    monkeypatch.setattr(study, "group_photos", lambda *_: [])

    def store(version, length):
        vector = np.zeros(768, dtype="<f4")
        vector[0] = length
        data = {"score": 0.4, "embedding": base64.b64encode(vector).decode()}
        cache.store_inference("a", curator.MODEL, version, data)

    store("older", 1)
    with pytest.raises(ValueError, match="Curator development"):
        study.load_dev(tmp_path, cache, album, "curator")
    store(curator.REVISION, 0)
    with pytest.raises(ValueError, match="normalized"):
        study.load_dev(tmp_path, cache, album, "curator")
    store(curator.REVISION, 1)
    sim, visual, scores, labels = study.load_dev(tmp_path, cache, album, "curator")
    assert (sim.tolist(), visual, scores.tolist(), labels.tolist()) == (
        [[1]],
        [],
        [[0.4]],
        [5],
    )


def test_partition_preserves_transitive_groups_and_rejects_impossible_quota(np):
    sim = np.eye(8)
    sim[0, 1] = sim[1, 0] = 0.95
    sim[2, 3] = sim[3, 2] = 0.91
    for threshold, linked in [(0.93, {0, 1, 2}), (0.90, {0, 1, 2, 3})]:
        groups = study.clusters(sim, [[1, 2]], threshold)
        assert set(groups[0]) == linked
        for seed in range(10):
            past, query = study.partition(groups, 0.5, seed)
            assert len(past) == len(query) == 4
            assert set(past) | set(query) == set(range(8))
            assert linked <= set(past) or linked <= set(query)
    with pytest.raises(ValueError, match="without splitting"):
        study.partition([[0, 1]], 0.5, 0)


def test_kernel_ridge_matches_direct_fit_with_free_intercept(np):
    rng = np.random.default_rng(42)
    x, query, y = rng.normal(size=(7, 3)), rng.normal(size=(4, 3)), rng.normal(size=7)
    centered = x - x.mean(axis=0)
    coef = np.linalg.solve(
        centered.T @ centered + np.eye(3), centered.T @ (y - y.mean())
    )
    expected = (query - x.mean(axis=0)) @ coef
    actual = study.ridge(x @ x.T, query @ x.T, y)
    np.testing.assert_allclose(actual, (expected - expected.mean()) / expected.std())


def test_binary_history_cannot_distinguish_lower_star_ratings(np):
    def predict(stars):
        return study.history_scores(
            np.eye(5), np.eye(5), np.arange(5), np.array(stars), 4
        )

    first = predict([5, 1, 2, 3, 5])
    second = predict([5, 4, 2, 1, 5])
    for method in ("base", "binary", "shuffled binary", "binary alone"):
        np.testing.assert_allclose(first[method], second[method])
    assert not np.allclose(first["stars"], second["stars"])
    assert not np.allclose(first["stars"], first["shuffled stars"])
    constant = predict([1] * 5)
    for method in ("binary", "stars"):
        np.testing.assert_allclose(constant[method], constant["base"])


@pytest.mark.parametrize("binary", [True, False])
def test_interactive_charges_every_revealed_label_once(np, binary):
    seen = []

    def reveal(i):
        seen.append(i)
        return i % 2 if binary else i % 5 + 1

    order = study.interactive(np.eye(23), np.arange(23), reveal, binary=binary)
    assert seen == order
    assert order[:4] == [22, 21, 20, 19]
    assert len(order) == len(set(order)) == 6
    assert study._counts(np.arange(23) % 5 + 1, order) == (1, 4, 6, 23)


def test_summary_gives_each_owner_one_vote_across_repeats(np):
    rows = [
        {"base": (0, 1, 3, 10), "binary": (1, 1, 3, 10)},
        {"base": (1, 1, 3, 10), "binary": (1, 1, 3, 10)},
        {"base": (3, 3, 3, 10), "binary": (2, 3, 3, 10)},
        {"base": (3, 3, 3, 10), "binary": (1, 3, 3, 10)},
    ]
    result = " ".join(study.summarize(rows, 2).split())
    assert "base 7/8 87.5% 75.0%" in result
    assert "binary 5/8 62.5% 75.0% +0.0" in result
    assert result.endswith("1/2")
