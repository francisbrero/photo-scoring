"""Keep the product comparison independent of the per-trip recall target."""

import hashlib

import pytest

from evals.selection import coverage_audit as audit


def test_ai_reference_is_fixed_before_the_app_runs():
    trips = audit.manifest()
    assert len(trips) == 15 == len({row["region"] for row in trips.values()})
    assert set(trips) == {f"z{n:03}" for n in range(69, 84)}
    answers = audit.answers(set(trips))
    assert len(answers) == 15
    for key, edits in answers.items():
        assert edits["primary"] == audit._read("edits")[key]["primary"]
        for repeat in ("same", "shuffled"):
            assert edits[repeat] == audit._read("repeats")[key][repeat][:10]
    totals = [
        sum(len(set(r["primary"]).intersection(r[k])) for r in answers.values())
        for k in ("same", "shuffled")
    ]
    assert totals == [110, 100]
    assert (
        sum(len(set.intersection(*map(set, r.values()))) for r in answers.values())
        == 88
    )
    with pytest.raises(ValueError, match="Missing"):
        audit.answers(set(trips) - {"z069"})


@pytest.mark.parametrize("field", ["region", "credit", "collection", "rows", "license"])
def test_must_exclude_previous_contributors_and_regions(monkeypatch, field):
    trips = audit.manifest()
    earlier = audit.opening_audit.manifest()["z046"]
    trips["z069"][field] = "unknown" if field == "license" else earlier[field]
    monkeypatch.setattr(audit, "_read", lambda name: trips)
    with pytest.raises(ValueError):
        audit.manifest()


def test_scene_calibration_is_frozen():
    pytest.importorskip("numpy")
    from photo_score.triage import coverage

    assert hashlib.sha256(coverage.WEIGHTS.read_bytes()).hexdigest() == (
        "2f97e90f28013035eeb9500210939f843997f1795061297d5e72dce7798cf054"
    )


def test_frozen_rankings_cannot_skip_a_trip_or_count_a_photo_twice():
    indices = audit._read("orders")
    keys = set(audit.manifest())
    with pytest.raises(ValueError, match="saved trips"):
        audit.decode(indices, keys - {"z069"})
    corrupt = indices["z069"]
    method = corrupt.pop(audit.BASELINE)
    with pytest.raises(ValueError, match="four frozen"):
        audit.decode(indices, keys)
    corrupt[audit.BASELINE] = method[:-1] + method[:1]
    with pytest.raises(ValueError, match="100 distinct"):
        audit.decode(indices, keys)


def test_full_replay_never_uses_synthetic_ids_for_exports(tmp_path):
    from evals.selection import travel_regression

    for option in ("gallery", "replay_folders"):
        with pytest.raises(ValueError, match="real photographs"):
            travel_regression.run(frozen=True, **{option: tmp_path / "output"})
    with pytest.raises(ValueError, match="four fixed"):
        travel_regression.run(coverage=True, controls=True)
    assert not list(tmp_path.iterdir())


def test_history_includes_the_same_fifteen_new_trips_once(monkeypatch):
    from evals.selection import travel_regression

    def no_photos(*args, **kwargs):
        pytest.fail("A frozen replay must not read photos or use the ranking model.")

    monkeypatch.setattr(audit.editor, "inputs", no_photos)
    monkeypatch.setattr(audit.editor, "load_trips", no_photos)
    monkeypatch.setattr(audit, "orders", no_photos)
    result = travel_regression.run(frozen=True)
    expected = {
        audit.CANDIDATE: (770, 46, 126, 8),
        audit.BASELINE: (751, 36, 123, 6),
        "SigLIP": (715, 31, 116, 5),
        "Apple Vision": (365, 0, 52, 0),
    }
    assert result.keys() == expected.keys()
    for method, row in result.items():
        all_trips, fresh = row["all"], row["trips_69_to_83"]
        assert all_trips["trips"] == 91 and fresh["trips"] == 15
        assert (
            all_trips["hits_in_30"],
            all_trips["passed"],
            fresh["hits_in_30"],
            fresh["passed"],
        ) == expected[method]
        assert all_trips == row["repeats"]["app_against_each"]["primary"]
        batches = [v for k, v in row.items() if k not in ("all", "repeats")]
        assert sum(v["trips"] for v in batches) == len(all_trips["hits_by_trip"])
        assert {
            k: n for batch in batches for k, n in batch["hits_by_trip"].items()
        } == all_trips["hits_by_trip"]
    assert result[audit.CANDIDATE]["repeats"]["passed_all_three"] == 27


def test_more_hits_do_not_establish_nine_on_every_trip():
    pytest.importorskip("numpy")
    frames = {k: [f"{k}{i:03}" for i in range(1, 101)] for k in ("a", "b")}
    edits = {k: {"primary": list(range(22, 32))} for k in frames}
    ranked = {
        name: {k: row.copy() for k, row in frames.items()} for name in audit.METHODS
    }
    # Each control has nine. The second control loses one.
    a = ranked[audit.BASELINE]["b"]
    a[29], a[39] = a[39], a[29]
    # The candidate finds all ten in one trip, still only eight in the other.
    b = ranked[audit.CANDIDATE]
    b["b"] = a.copy()
    b["a"][15], b["a"][30] = b["a"][30], b["a"][15]
    result = audit.compare(frames, ranked, edits)
    assert result["opening_unchanged"] and result["passed_selection_checks"]
    assert not result["met_recall_goal"]
    assert audit.changes(result["scores"]) == {
        "percentage_points": 5.0,
        "interval_95": [0.0, 10.0],
        "better": 1,
        "same": 1,
        "worse": 0,
    }
    b["a"][0], b["a"][1] = b["a"][1], b["a"][0]
    assert not audit.compare(frames, ranked, edits)["passed_selection_checks"]
    b["a"][0], b["a"][1] = b["a"][1], b["a"][0]
    b["a"].pop()
    incomplete = audit.compare(frames, ranked, edits)
    assert not incomplete["passed_selection_checks"]
    assert incomplete["scores"][audit.CANDIDATE]["primary"]["total"]["unscored"] == 1


def test_feature_store_checks_identity_revision_and_precision(tmp_path):
    np = pytest.importorskip("numpy")
    from evals.selection import scene_features as features

    ids = [f"{i:03}" for i in range(100)]
    path = tmp_path / "test.npz"
    pe, fg = np.eye(100, 1024), np.eye(100, 768)
    features.save(path, ids, pe, fg)
    x, y = features.read(path, ids)
    assert np.array_equal(pe, x) and np.array_equal(fg, y)
    assert x.dtype == y.dtype == np.float32
    with pytest.raises(FileExistsError):
        features.save(path, ids, pe, fg)
    with pytest.raises(ValueError, match="input"):
        features.read(path, ids[::-1])
    with pytest.raises(ValueError, match="norm"):
        features.save(tmp_path / "bad.npz", ids, pe, fg * 0.1)
    assert not (tmp_path / "bad.npz").exists()
    with pytest.raises(ValueError, match="half-precision"):
        features.save(tmp_path / "bad.npz", ids, pe[:, :-1], fg)
    np.savez(tmp_path / "old.npz", ids=ids, revision="old")
    with pytest.raises(ValueError, match="input"):
        features.read(tmp_path / "old.npz", ids)


def test_scene_cache_preserves_original_encoder_precision(tmp_path, monkeypatch):
    from types import SimpleNamespace

    np = pytest.importorskip("numpy")
    from evals.selection import scene_features as features
    from photo_score.inference.local.scene_models import Assessment

    photos = []
    for i in range(100):
        source = tmp_path / str(i)
        raw = str(i).encode()
        source.write_bytes(raw)
        photos.append(
            SimpleNamespace(image_id=hashlib.sha256(raw).hexdigest(), file_path=source)
        )
    ids = sorted(photo.image_id for photo in photos)
    pe, fg = np.zeros(1024), np.zeros(768)
    # A valid half-precision norm that changes if normalized before saving.
    pe[0], fg[0] = 0.99951171875, 1.0
    assessment = Assessment.from_vectors(pe, fg)
    monkeypatch.setattr(features.SceneModels, "assess", lambda *_: assessment)
    features.prepare({"example": photos}, root=tmp_path)
    saved = tmp_path / features.REVISION / "features" / "example.npz"
    with np.load(saved, allow_pickle=False) as data:
        assert np.array_equal(data["perception"][0], pe)
    assert np.array_equal(features.read(saved, ids)[0][0], assessment.vectors()[0])


def test_public_positions_reproduce_all_references_and_intervals():
    pytest.importorskip("numpy")
    result = audit.frozen()
    assert result["opening_unchanged"] and result["passed_selection_checks"]
    assert not result["met_recall_goal"]
    assert result["changes"] == {
        "percentage_points": 2.0,
        "interval_95": [-4.0, 8.0],
        "better": 5,
        "same": 6,
        "worse": 4,
    }
    for method, expected in {
        audit.CANDIDATE: [(126, 8), (131, 10), (131, 9)],
        audit.BASELINE: [(123, 6), (118, 5), (120, 5)],
        "SigLIP": [(116, 5), (118, 5), (117, 6)],
        "Apple Vision": [(52, 0), (45, 0), (50, 0)],
    }.items():
        rows = result["scores"][method]
        for role, counts in zip(("primary", "same", "shuffled"), expected, strict=True):
            totals = rows[role]["total"]
            assert (totals["hits"], totals["passed"]) == counts
            assert totals["reviewed"] == 450 and totals["unscored"] == 0
    repeats = result["scores"][audit.CANDIDATE]["primary"]["agreement"]
    assert repeats["same"]["hits"] == 145
    assert repeats["shuffled"]["hits"] == 137
    assert repeats["unanimous"] == {"picks": 88, "app_found": 81}
