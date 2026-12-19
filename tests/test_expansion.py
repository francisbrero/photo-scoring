"""Reproduce the expanded travel comparison with no network or private photos."""

import hashlib
from types import SimpleNamespace

import pytest

from evals.selection import editor, editor_albums, expansion
from evals.selection import expansion_albums as albums
from evals.selection import reserve

IDS = [str(i).zfill(3) for i in range(1, 101)]


def test_new_development_set_has_two_independent_edits_and_no_overlap():
    trips = albums.manifest()
    edits = expansion.choices()
    assert len(trips) == 112 and trips.keys() == edits.keys()
    earlier = [
        *editor_albums.development().values(),
        *editor_albums.audit_trips().values(),
    ]
    all_trips = earlier + list(trips.values())
    assert len({t["credit"] for t in all_trips}) == len(all_trips)
    assert len({t["collection"] for t in all_trips}) == len(all_trips)
    assert len({i for t in trips.values() for i in t["rows"]}) == len(trips) * 100
    assert len({t["region"] for t in trips.values()}) == len(trips)
    agreement = 0
    for name, trip in trips.items():
        assert int(trip["region"][:8], 16) % 5
        assert trip["license"] in editor_albums.LICENSES.values()
        assert len(trip["rows"]) == 100
        assert set(edits[name]) == {"primary", "repeat"}
        a, b = [editor.reference(IDS, cells) for cells in edits[name].values()]
        agreement += len(set(a) & set(b))
    assert agreement == 379 + 298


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


def test_reserve_scores_every_method_before_opening_picks(monkeypatch, tmp_path):
    complete = []
    records = [SimpleNamespace(image_id=key) for key in IDS]
    monkeypatch.setattr(albums, "manifest", lambda reserve: {} if reserve else None)
    monkeypatch.setattr(reserve, "load_trips", lambda _: {"z001": records})
    monkeypatch.setattr(reserve, "parameters", lambda: {"a": None, "b": None})

    def rank(root, items, mode, criterion, *, siglip_weights=None):
        assert root == tmp_path and criterion == "keepers"
        assert dict(items) == {"z001": records}
        complete.append(mode)
        return {"z001": IDS if len(complete) == 1 else IDS[::-1]}

    def answers(*, reserve):
        assert reserve
        assert complete == ["apple-siglip", "apple-siglip", "apple"]
        return {"z001": {"primary": list(range(1, 11))}}

    monkeypatch.setattr(reserve, "rank_collections", rank)
    monkeypatch.setattr(expansion, "choices", answers)
    results = reserve.run(tmp_path)
    assert results["a"]["total"]["hits"] == 10
    assert results["b"]["total"]["hits"] == 0
    assert results[reserve.CONTROL]["total"]["hits"] == 0


def test_locked_reserve_is_disjoint_by_contributor_region_and_source():
    development = albums.manifest()
    reserve_trips = albums.manifest(reserve=True)
    frozen = expansion.choices(reserve=True)
    assert len(reserve_trips) == 16 and reserve_trips.keys() == frozen.keys()
    all_extra = [*development.values(), *reserve_trips.values()]
    assert len({t["region"] for t in all_extra}) == len(all_extra)
    assert len({i for t in all_extra for i in t["rows"]}) == len(all_extra) * 100
    combined = [
        *editor_albums.development().values(),
        *editor_albums.audit_trips().values(),
        *all_extra,
    ]
    assert len({t["credit"] for t in combined}) == len(combined)
    assert len({t["collection"] for t in combined}) == len(combined)
    for name, trip in reserve_trips.items():
        assert not int(trip["region"][:8], 16) % 5
        assert trip["license"] in editor_albums.LICENSES.values()
        assert len(trip["rows"]) == 100
        assert set(frozen[name]) == {"primary"}
        editor.reference(IDS, frozen[name]["primary"])


def test_export_picks_uses_exact_files_and_protects_existing_folders(
    monkeypatch, tmp_path
):
    from photo_score.storage.models import ImageRecord

    photos = []
    for key in reversed(IDS):
        source = tmp_path / f"{key}.jpg"
        source.write_bytes(key.encode())
        photos.append(
            ImageRecord(
                image_id=key,
                file_path=source,
                filename=source.name,
                relative_path=source.name,
            )
        )
    monkeypatch.setattr(editor, "load_trips", lambda _: {"z001": photos})
    numbers = list(range(1, 101, 10))
    edits = {"z001": {"primary": numbers}}
    monkeypatch.setattr(expansion, "choices", lambda reserve: edits if reserve else {})
    albums.export_picks(tmp_path)
    copies = tmp_path / "keepers" / "z001"
    assert sorted(p.read_text() for p in copies.iterdir()) == editor.reference(
        IDS, numbers
    )
    (copies / "001.jpg").write_bytes(b"edited")
    with pytest.raises(FileExistsError):
        albums.export_picks(tmp_path)
    assert (copies / "001.jpg").read_bytes() == b"edited"
