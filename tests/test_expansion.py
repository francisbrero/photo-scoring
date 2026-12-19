"""Reproduce the expanded travel comparison with no network or private photos."""

import hashlib

import pytest

from evals.selection import editor, editor_albums, expansion
from evals.selection import expansion_albums as albums

IDS = [str(i).zfill(3) for i in range(1, 101)]


def test_new_development_set_has_two_independent_edits_and_no_overlap():
    trips = albums.manifest()
    edits = expansion.choices()
    assert len(trips) == 64 and trips.keys() == edits.keys()
    earlier = [
        *editor_albums.development().values(),
        *editor_albums.audit_trips().values(),
    ]
    all_trips = earlier + list(trips.values())
    assert len({t["credit"] for t in all_trips}) == len(all_trips)
    assert len({t["collection"] for t in all_trips}) == len(all_trips)
    assert len({i for t in trips.values() for i in t["rows"]}) == len(trips) * 100
    agreement = 0
    for name, trip in trips.items():
        assert int(trip["region"][:8], 16) % 5
        assert trip["license"] in editor_albums.LICENSES.values()
        assert len(trip["rows"]) == 100
        assert set(edits[name]) == {"primary", "repeat"}
        a, b = [editor.reference(IDS, cells) for cells in edits[name].values()]
        agreement += len(set(a) & set(b))
    assert agreement == 379


def test_restore_checks_metadata_for_every_source_before_downloading(
    monkeypatch, tmp_path
):
    trip = {
        "credit": "https://www.flickr.com/photos/test/",
        "license": "CC BY",
        "region": hashlib.sha256(b"(-1, 2)").hexdigest(),
        "rows": list(range(100)),
    }
    source = {
        "uid": "test",
        "licensename": "Attribution License",
        "latitude": -0.5,
        "longitude": 5.2,
    }

    def rows(metadata, indices):
        for i in indices:
            url = f"http://farm12.staticflickr.com/1/{i}_123456abcd_b.jpg"
            yield i, dict(source, downloadurl=url)

    monkeypatch.setattr(albums, "_rows", rows)
    file = tmp_path / "metadata.parquet"
    urls = albums.links(file, {"sample": trip})["sample"]
    assert len(urls) == 100
    assert "https://live.staticflickr.com/1/99_123456abcd.jpg" in urls
    for key in ("credit", "license", "region"):
        with pytest.raises(ValueError, match="Unexpected author"):
            albums.links(file, {"sample": trip | {key: "changed"}})
    with pytest.raises(ValueError, match="distinct source"):
        albums.links(file, {"a": trip, "b": trip})
    monkeypatch.setattr(albums, "_rows", lambda *_: [])
    with pytest.raises(ValueError, match="Missing"):
        albums.links(file, {"sample": trip})


def test_edits_stay_separate_and_unscored_keepers_cannot_disappear():
    edit = {"primary": list(range(1, 11)), "repeat": list(range(91, 101))}
    ids = {"one": IDS, "two": IDS}
    orders = {"one": IDS, "two": IDS[2:]}
    results = expansion.evaluate(ids, orders, {"one": edit, "two": edit})
    primary = results["primary"]
    assert primary["trips"]["one"]["passed"]
    assert primary["total"]["hits"] == 18 and primary["total"]["passed"] == 1
    assert primary["total"]["ninth"] is None
    assert primary["total"]["unscored"] == 2
    assert results["repeat"]["total"]["hits"] == 0
    with pytest.raises(ValueError, match="trips"):
        expansion.evaluate(ids, orders, {"one": edit})
    with pytest.raises(ValueError, match="edits"):
        expansion.evaluate(
            ids, orders, {"one": edit, "two": {"primary": edit["primary"]}}
        )
