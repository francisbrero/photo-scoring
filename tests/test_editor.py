"""Verify the travel editor protocol without weights, photos or network access."""

import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from evals.selection import editor, editor_albums, editor_audit


IDS = [f"{i:03}" for i in range(1, 101)]
TEN = list(range(1, 11))


def test_measure_counts_exact_cells_and_rejects_a_better_pooled_score(
    tmp_path, monkeypatch
):
    ranked = False
    photos = [SimpleNamespace(image_id=h) for h in reversed(IDS)]
    trips = {"first": photos, "second": photos}
    monkeypatch.setattr(editor, "inputs", lambda test: trips)

    def predict(root, items, backend, criterion):
        nonlocal ranked
        assert dict(items) == trips and criterion == "keepers"
        ranked = True
        return {"first": IDS, "second": IDS[:8] + IDS[10:32] + IDS[8:10] + IDS[32:]}

    def labels(test):
        assert ranked
        return dict.fromkeys(trips, TEN)

    monkeypatch.setattr(editor, "rank_060", predict)
    monkeypatch.setattr(editor, "choices", labels)
    result = editor.run(tmp_path, "apple", test=True)
    a, b = result["trips"].values()
    assert a["hits"] + b["hits"] == 18
    assert a["passed"] and not b["passed"] and not result["all_passed"]
    assert a["ninth"] == 9 and b["ninth"] == 31
    assert a["reviewed"] == b["reviewed"] == 30


def test_exact_budget_unscored_and_independent_top_five():
    result = editor.measure(IDS, IDS[:8] + IDS[10:31] + IDS[8:9], TEN[::-1])
    assert result["five_best_in_five"] == 0
    assert result["hits_in_ten"] == 8
    assert result["ranks"][:2] == [None, 30]
    assert result["ninth"] == 30 and result["passed"]
    assert result["unscored"] == 70
    assert result["recall"] == 0.9 and result["precision"] == 0.3


@pytest.mark.parametrize("bad", [0, 101, 2, True, 1.0, "1"])
def test_reference_needs_ten_valid_distinct_cells(bad):
    with pytest.raises(ValueError, match="distinct cells"):
        editor.reference(IDS, [bad, *TEN[1:]])


def test_development_manifest_and_cell_numbers():
    inputs = editor_albums.folders()
    picks = editor.choices()
    trips = editor_albums.development()
    assert set(inputs) == set(picks) == {"ams", *trips}
    assert len({t["credit"] for t in trips.values()}) == len(trips)
    assert len({digest for _, digest in inputs.values()}) == len(inputs)
    assert all(
        source.split("/")[0] not in {"Istanbul", "New York"}
        for t in trips.values()
        for source in t["sources"]
    )
    for numbers in picks.values():
        assert len(editor.reference(IDS, numbers)) == 10


def test_repeat_edit_does_not_replace_the_primary_reference():
    original = editor.choices()
    repeated = json.loads(
        Path(editor.__file__).with_name("editor-repeat.json").read_text()
    )
    assert set(repeated) == set(original)
    for numbers in repeated.values():
        editor.reference(IDS, numbers)
    assert sum(len(set(row) & set(repeated[k])) for k, row in original.items()) == 194


def test_extra_contributors_stay_out_of_training_and_original_tests():
    extra = editor_albums.audit_trips()
    extra_keys = editor.audit_choices()
    test = editor.choices(test=True)
    repeat = editor.audit_choices(repeat=True)
    assert set(extra) == set(extra_keys) == set(editor_albums.folders(audit=True))
    assert len(extra) == 6 and set(extra).isdisjoint(editor.choices())
    assert set(repeat) == set(test) == {"ist", "nyc"}
    assert sorted(len(set(repeat[k]) & set(test[k])) for k in repeat) == [4, 6]
    trips = [*editor_albums.development().values(), *extra.values()]
    assert len({t["credit"] for t in trips}) == len(trips)
    ids = [t["collection"] for t in trips]
    ids.extend(digest for _, digest in editor.BLIND.values())
    assert len(set(ids)) == len(ids)
    for row in [*extra_keys.values(), *repeat.values()]:
        editor.reference(IDS, row)


def test_audit_ranks_every_trip_before_accessing_answers(tmp_path, monkeypatch):
    trips = {"ist": [SimpleNamespace(image_id=h) for h in IDS]}
    completed = []
    monkeypatch.setattr(editor_audit, "inputs", lambda test: trips if test else {})

    def rank(root, items, backend, criterion):
        assert root == tmp_path and dict(items) == trips and criterion == "keepers"
        completed.append(backend)
        return {"ist": IDS if backend == "apple-siglip" else IDS[::-1]}

    def read(repeat):
        assert repeat and completed == ["apple-siglip", "apple"]
        return {"ist": TEN}

    monkeypatch.setattr(editor_audit, "rank_060", rank)
    monkeypatch.setattr(editor_audit, "audit_choices", read)
    results = editor_audit.run(tmp_path, repeat=True)
    assert results["apple-siglip"]["ist"]["hits"] == 10
    assert results["apple"]["ist"]["hits"] == 0


def test_conditional_choice_fit_uses_only_the_remaining_frames():
    np = pytest.importorskip("numpy")
    pytest.importorskip("scipy")
    from scipy.optimize import check_grad

    from evals.selection.fit_editor import _loss, _steps

    # The second edit starts from a full set. Repeated scenes have a cost
    # only after the editor has actually made a choice.
    clip = np.array([[1, 0], [1, 0], [0, 1]], dtype=float)
    vision = np.eye(3)
    steps = _steps(clip, vision, [[0, 2], [2, 1]])
    picked, mask, costs, weights = steps
    assert picked.argmax(axis=1).tolist() == [0, 2, 2, 1]
    assert mask.sum(axis=1).tolist() == [0, 1, 0, 1]
    assert not costs[[0, 2]].any()
    assert costs[1, 1] == pytest.approx((1, 0))
    assert np.all(weights == 0.5)
    x = np.arange(12, dtype=float).reshape(1, 3, 4) / 10
    groups = np.zeros(4, dtype=int)
    args = (x, groups, *steps)
    assert (
        check_grad(
            lambda w: _loss(w, *args)[0],
            lambda w: _loss(w, *args)[1],
            np.linspace(-1, 1, 6),
        )
        < 1e-5
    )


def test_sources_require_the_recorded_photographer_and_licence():
    trip = {
        "sources": ["Town/7"],
        "credit": "https://www.flickr.com/photos/editor/",
        "license": "CC BY",
        "skip": [3],
    }
    header = "video_b\tlicense_s\turl_s\turlpage_s\n"
    rows = "".join(
        f"False\tAttribution License\thttp://farm1.staticflickr.com/1/{i}_123456abcd.jpg\thttp://www.flickr.com/photos/editor/{i}/\n"
        for i in range(101)
    )
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("Town/7.csv", header + rows)
    with ZipFile(data) as archive:
        result = editor_albums.links(archive, trip)
        assert len(set(result)) == 100
        assert all(url.startswith("https://live.staticflickr.com/1/") for url in result)
        for change in ({"credit": "other"}, {"license": "CC BY-SA"}, {"skip": [0, 1]}):
            with pytest.raises(ValueError, match="Unexpected"):
                editor_albums.links(archive, trip | change)


def test_gallery_embeds_only_previews_and_exact_frame_positions(tmp_path, monkeypatch):
    from evals.selection import editor_gallery as gallery

    monkeypatch.setattr(gallery, "_preview", lambda p, size: "cGl4ZWxz")
    frames = [
        SimpleNamespace(image_id=key, filename=key + ".jpg")
        for key in ["key-a", "key-b"]
    ]
    result = gallery.album(
        "Example", frames[::-1], ["key-a"], {"Example method": ["key-b", "key-a"]}
    )
    assert result["previews"] == ["cGl4ZWxz", "cGl4ZWxz"]
    assert result["orders"] == {"Example method": [1, 0]}
    assert result["picks"] == [0]
    assert "repeats" not in result
    alternatives = gallery.album(
        "Example",
        frames[::-1],
        ["key-a"],
        {"Example method": ["key-b", "key-a"]},
        repeats={"same": ["key-b"], "shuffled": ["key-a"]},
    )
    assert alternatives == result | {"repeats": {"same": [1], "shuffled": [0]}}
    panel = gallery.album(
        "Example",
        frames[::-1],
        ["key-a"],
        {"Example method": ["key-b", "key-a"]},
        panel=[["key-a"], ["key-b"], ["key-b"]],
    )
    assert panel == result | {"panel": [[0], [1], [1]]}
    for invalid in (
        [],
        [["key-a"]],
        [["key-b"], ["key-a"]],
        [["key-a"], []],
        [["key-a"], ["key-c"]],
    ):
        with pytest.raises(ValueError, match="panel"):
            gallery.album(
                "Example",
                frames,
                ["key-a"],
                {"Example method": ["key-a", "key-b"]},
                panel=invalid,
            )
    with pytest.raises(ValueError, match="Both repeat editors"):
        gallery.album(
            "Example",
            frames,
            ["key-a"],
            {"Example method": ["key-a", "key-b"]},
            repeats={"same": ["key-b"], "shuffled": []},
        )
    with pytest.raises(ValueError):
        gallery.album("Example", frames, ["key-a"], {"Example method": ["key-b"]})
    output = tmp_path / "audit.html"
    gallery.write_gallery(output, [result], "</script><script>unexpected()</script>")
    page = output.read_text(encoding="utf-8")
    assert "__DATA__" not in page and page.count("</script>") == 1
    assert "img-src data:" in page and "https://" not in page
    assert str(tmp_path) not in page
    with pytest.raises(FileExistsError):
        gallery.write_gallery(output, [result], "replace")
    assert output.read_text(encoding="utf-8") == page
    broken = tmp_path / "partial.html"
    with pytest.raises(TypeError):
        gallery.write_gallery(broken, [result, {"invalid": object()}], "é")
    assert not broken.exists()
