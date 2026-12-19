"""Verify the travel editor protocol without weights, photos or network access."""

import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from evals.selection import editor, editor_albums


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

    monkeypatch.setattr(editor, "rank_collections", predict)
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
    assert set(repeated) == {k for k in original if not k.startswith("mix-")}
    for numbers in repeated.values():
        editor.reference(IDS, numbers)
    assert (
        sum(
            len(set(row) & set(repeated[k]))
            for k, row in original.items()
            if k in repeated
        )
        == 100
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
