"""An edit under test should never get to vote for itself."""

import json
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")

from evals.selection import fit_visual, reliability  # noqa: E402


def test_frozen_edit_study_uses_all_twelve_ballots_for_each_trip():
    report = reliability.run()
    totals = report["summary"]
    assert len(report["trips"]) == 16
    assert totals["another_edit"] == {
        "edits": 2112,
        "best_five": 7234,
        "shared_ten": 14748,
        "hits": 19632,
        "passed": 1781,
    }
    assert totals["app"]["hits"] == 1524
    assert totals["other_eleven"]["hits"] == 1875
    assert totals["original_vs_twelve"]["passed"] == 15
    assert totals["original_vs_app"]["hits"] == 125
    assert totals["compatibility"] == {
        "max_hits": 1920,
        "max_edits_at_nine": 192,
        "trips_possible": 16,
        "slots_needed_on_hardest_trip": 19,
    }
    assert totals["distinct_frames"] == {
        "picked": 336,
        "unanimous": 54,
        "app_found_unanimous": 47,
        "app_found_picked": 236,
    }


def test_context_changes_use_only_the_twelve_locked_top_tens():
    result = reliability.context_review()
    app = result["app"]
    assert app["hits"] == 1524
    assert app["unanimous"] == 47
    for row in result.values():
        assert row["edits"] == 192
        assert row["hits"] == app["hits"] + row["gained"] - row["lost"]
        assert 0 <= row["unanimous"] <= 54
    assert result["condition"] == {
        "changed": 49,
        "edits": 192,
        "hits": 1569,
        "gained": 81,
        "lost": 36,
        "passed": 88,
        "all_passed": 3,
        "distinct": 247,
        "unanimous": 49,
    }
    assert result["combined"]["hits"] == 1574
    assert result["combined"]["passed"] == 83
    assert result["combined"]["all_passed"] == 3
    assert result["coverage"] == {
        "changed": 75,
        "edits": 192,
        "hits": 1596,
        "gained": 136,
        "lost": 64,
        "passed": 94,
        "all_passed": 2,
        "distinct": 242,
        "unanimous": 51,
    }


def test_context_changes_reject_a_different_baseline(tmp_path):
    orders = json.loads(reliability.ORDERS.read_text(encoding="utf-8"))
    order = orders[reliability.sample()[0]]
    order[29], order[30] = order[30], order[29]
    changed = tmp_path / "different.json"
    changed.write_text(json.dumps(orders), encoding="utf-8")
    with pytest.raises(ValueError, match="different baseline"):
        reliability.context_review(changed)


def test_each_top_ten_is_withheld_and_extensions_get_no_votes():
    common = list(range(1, 10))
    extras = list(range(51, 71))
    panel = [common + [i] + extras for i in range(10, 22)]
    app = common + list(range(22, 101)) + list(range(10, 22))
    study = reliability.compare(common + [22], panel, app)
    assert study["another_edit"] == {
        "edits": 132,
        "best_five": 132 * 5,
        "shared_ten": 132 * 9,
        "hits": 132 * 9,
        "passed": 132,
    }
    assert study["other_eleven"]["hits"] == 12 * 9
    assert study["original_vs_twelve"]["hits"] == 10
    assert study["compatibility"]["min_slots_for_all"] == 9
    assert study["compatibility"]["max_hits"] == 120
    assert study["compatibility"]["max_summaries_at_90"] == 12


def test_ties_keep_app_order_and_each_editor_gets_one_vote_per_pick():
    app = [5, 1, 4, 2, 3]
    assert reliability.by_votes(np.array([0, 3, 1, 3, 1]), app) == [4, 2, 5, 3, 1]
    assert app == [5, 1, 4, 2, 3]


def test_study_checks_positions_panel_size_and_trips(tmp_path):
    app = list(range(1, 101))
    edit = app[:30]
    with pytest.raises(ValueError, match="twelve"):
        reliability.compare(app[:10], [edit] * 11, app)
    with pytest.raises(ValueError, match="30 distinct"):
        reliability.compare(app[:10], [edit] * 11 + [edit[:29] + [10]], app)
    with pytest.raises(ValueError, match="100 distinct"):
        reliability.compare(app[:10], [edit] * 12, app[:-1] + [True])
    file = tmp_path / "ranks.json"
    file.write_text(json.dumps({}))
    with pytest.raises(ValueError, match="sixteen"):
        reliability.run(file)


def test_validation_orders_require_a_fresh_file_and_withheld_trips(tmp_path):
    file = tmp_path / "orders.json"
    with pytest.raises(ValueError, match="withheld"):
        fit_visual.run(tmp_path / "fit.npz", validation_orders=file)
    file.write_text("unchanged")
    with pytest.raises(FileExistsError):
        fit_visual.run(None, validation_orders=file)
    assert file.read_text() == "unchanged"


def test_validation_exports_only_out_of_fold_display_positions(tmp_path, monkeypatch):
    ids = [f"image-{i:03d}" for i in range(100, 0, -1)]
    data = {
        str(i): SimpleNamespace(
            fold=i % 5,
            training_only=i == 5,
            album=SimpleNamespace(ids=ids, fold=i % 5),
            edits={"primary": list(range(1, 11))},
        )
        for i in range(6)
    }

    def fitted(_data, _pairs, fold, **kwargs):
        def ranking(album, _vectors):
            assert fold == album.fold
            return ids[fold:] + ids[:fold]

        return SimpleNamespace(order=ranking)

    monkeypatch.setattr(fit_visual.fit_contenders, "development", lambda **kw: data)
    monkeypatch.setattr(fit_visual, "projections", lambda *args: None)
    monkeypatch.setattr(fit_visual, "vectors", lambda *args: None)
    monkeypatch.setattr(fit_visual, "fit", fitted)
    result = tmp_path / "numbers.json"
    fit_visual.run(None, validation_orders=result)
    numbered = json.loads(result.read_text())
    assert set(numbered) == {"0", "1", "2", "3", "4"}
    for k, order in numbered.items():
        expected = list(range(100, 0, -1))
        assert order == expected[int(k) :] + expected[: int(k)]


def test_gallery_aligns_edits_and_ranks_without_embedding_full_answers(
    tmp_path, monkeypatch
):
    from evals.selection import editor, editor_gallery

    frames = [
        SimpleNamespace(image_id=f"id-{i:03d}", filename=f"file-{i}.jpg")
        for i in range(100, 0, -1)
    ]
    monkeypatch.setattr(
        editor, "load_trips", lambda folders: {k: frames for k in folders}
    )
    monkeypatch.setattr(editor_gallery, "_preview", lambda photo, size: "preview")
    file = tmp_path / "study.html"
    reliability.gallery(file)
    encoded = file.read_text().split("const data=", 1)[1].split(";\n", 1)[0]
    albums = json.loads(encoded)["albums"]
    panels = json.loads(reliability.EDITS.read_text())
    ranks = json.loads(reliability.ORDERS.read_text())
    assert [a["name"] for a in albums] == reliability.sample()
    for album in albums:
        key = album["name"]
        assert album["files"][0] == "file-1.jpg"
        assert album["panel"] == [[i - 1 for i in row[:10]] for row in panels[key]]
        assert album["picks"] == album["panel"][0]
        assert list(album["orders"].values()) == [[i - 1 for i in ranks[key]]]
    with pytest.raises(FileExistsError):
        reliability.gallery(file)
