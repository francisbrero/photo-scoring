"""Reproduce the expanded travel comparison with no network or private photos."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from evals.selection import contender_audit, editor, editor_albums, expansion
from evals.selection import expansion_albums as albums
from evals.selection import reserve, scale, supplement, visual_audit

IDS = [str(i).zfill(3) for i in range(1, 101)]


def test_frozen_folds_survive_reordered_edits_and_manifests(monkeypatch):
    pytest.importorskip("scipy")
    from evals.selection import fit_contenders as fit

    # Reverse the edits independently of the matching region manifest.
    for module, name in (
        (editor, "choices"),
        (expansion, "choices"),
        (supplement, "manifest"),
    ):
        rows = getattr(module, name)()
        monkeypatch.setattr(
            module, name, lambda rows=rows: dict(reversed(rows.items()))
        )
    records = [SimpleNamespace(image_id=key) for key in IDS]
    monkeypatch.setattr(
        editor, "load_trips", lambda trips: dict.fromkeys(trips, records)
    )
    monkeypatch.setattr(fit, "Cache", lambda _: None)
    monkeypatch.setattr(fit, "cached_album", lambda *args, **kwargs: ({}, {}))
    monkeypatch.setattr(fit.Album, "from_cache", lambda *_: None)
    monkeypatch.setattr(fit, "_choices", lambda *_: ())
    examples = fit.development(extra_training=True)
    folds = {key: example.fold for key, example in examples.items()}
    # Commit to every assignment from the original 0.6.3 development run.
    assert hashlib.sha256(json.dumps(folds, sort_keys=True).encode()).hexdigest() == (
        "1213b0ceec0856248785043114a5880071d9b582fdc3995443f24476077b2bf1"
    )
    regions = {row["region"]: folds[key] for key, row in albums.manifest().items()}
    extra = supplement.manifest()
    for key, row in extra.items():
        assert folds[key] == regions.setdefault(row["region"], folds[key])
    original_manifest = albums.manifest
    reversed_trips = dict(reversed(original_manifest().items()))
    monkeypatch.setattr(
        albums,
        "manifest",
        lambda reserve=False: (
            original_manifest(reserve=True) if reserve else reversed_trips
        ),
    )
    assert supplement.folds(extra) == {key: folds[key] for key in extra}
    enlarged = fit.development(extra_training=True, paired=True, additional=24)
    assert {k: s.fold for k, s in enlarged.items() if k in examples} == folds
    assert sum(not s.training_only for s in enlarged.values()) == 142
    for key, row in scale.training(24)[0].items():
        sample = enlarged[key]
        assert sample.training_only
        assert sample.fold == regions.setdefault(row["region"], sample.fold)
    with pytest.raises(ValueError, match="paired"):
        fit.development(extra_training=True, additional=24)


def test_extra_training_prefixes_are_always_in_sample_order():
    trips, edits = scale.training()
    assert scale.agreement(edits) == {
        "trips": 192,
        "shared_five": 580,
        "shared_ten": 1168,
        "shared_thirty": 4138,
        "primary_ten_in_repeat_thirty": 1734,
        "repeat_ten_in_primary_thirty": 1722,
        "primary_trips_with_nine_in_repeat": 144,
        "repeat_trips_with_nine_in_primary": 139,
    }
    assert list(trips) == [f"v{i:03}" for i in range(1, len(trips) + 1)]
    assert trips.keys() == edits.keys()
    for size in (1, 48, 96, len(trips)):
        prefix, labels = scale.training(size)
        assert list(prefix) == list(trips)[:size]
        assert labels == {k: edits[k] for k in prefix}
    for invalid in (0, -1, 1.5, True, len(trips) + 1):
        with pytest.raises(ValueError, match="Choose between"):
            scale.training(invalid)


def test_training_replay_shares_one_ranking_and_excludes_alternatives(
    tmp_path, monkeypatch
):
    trips, _ = scale.training(1)
    photos = [SimpleNamespace(image_id=h) for h in reversed(IDS)]
    monkeypatch.setattr(editor, "load_trips", lambda _: {"v001": photos})
    calls = []

    def frozen(root, model, records):
        calls.append((root, model, records))
        return {"frozen": {"v001": IDS}}

    monkeypatch.setattr(visual_audit, "orders", frozen)
    edits = {
        "v001": {
            "primary": list(range(22, 52)),
            "repeat": list(range(31, 41)) + list(range(1, 21)),
        }
    }
    results = scale.replay(tmp_path, trips, edits)["frozen"]
    assert calls == [(tmp_path, visual_audit.MODEL, {"v001": photos})]
    assert results["primary"]["total"]["hits"] == 9
    assert results["primary"]["total"]["passed"] == 1
    assert results["repeat"]["total"]["hits"] == 0
    assert results["repeat"]["total"]["passed"] == 0
    assert results["repeat"]["trips"]["v001"]["ranks"] == list(range(31, 41))


def test_extra_training_rejects_reuse_and_incomplete_edits():
    trips, edits = scale.training(2)
    prior = visual_audit.manifest()["z033"]
    a, b = trips.values()
    for row in (
        dict(a, credit=prior["credit"]),
        dict(a, collection=b["collection"]),
        dict(a, rows=prior["rows"]),
        dict(a, rows=[a["rows"][0]] * 100),
        dict(a, license="CC BY-NC"),
        dict(a, region=prior["region"]),
        dict(a, region=""),
    ):
        with pytest.raises(ValueError):
            scale.validate(trips | {"v001": row})
    for key in ("repeat", "primary"):
        bad = edits["v001"].copy()
        bad[key] = bad[key][:10]
        with pytest.raises(ValueError, match="30 distinct"):
            supplement.validate_edits(trips, edits | {"v001": bad})
        bad.pop(key)
        with pytest.raises(ValueError, match="Two independent edits"):
            supplement.validate_edits(trips, edits | {"v001": bad})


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
    more = contender_audit.manifest()
    assert list(more) == [f"z{i:03}" for i in range(17, 33)]
    all_extra = [*development.values(), *reserve_trips.values(), *more.values()]
    assert len({t["region"] for t in all_extra}) == len(all_extra)
    assert len({i for t in all_extra for i in t["rows"]}) == len(all_extra) * 100
    combined = [
        *editor_albums.development().values(),
        *editor_albums.audit_trips().values(),
        *all_extra,
    ]
    assert len({t["credit"] for t in combined}) == len(combined)
    assert len({t["collection"] for t in combined}) == len(combined)
    for trip in (reserve_trips | more).values():
        assert not int(trip["region"][:8], 16) % 5
        assert trip["license"] in editor_albums.LICENSES.values()
        assert len(trip["rows"]) == 100
        assert all(0 <= i < 14_825_233 for i in trip["rows"])
    more_edits = contender_audit.answers()
    assert more_edits.keys() == more.keys()
    frozen = frozen | more_edits
    for name in reserve_trips | more:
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


def test_repeat_edit_does_not_replace_the_original_ten():
    from evals.selection import repeatability

    original = list(range(1, 11))
    edits = {"same": list(range(2, 32)), "shuffled": list(range(5, 35))}
    result = repeatability.compare(original, edits, [*range(1, 9), 31, 99])
    assert result["same"] == {
        "best_five": 4,
        "shared_ten": 9,
        "hits": 9,
        "passed": True,
        "app_found_shared": 7,
        "app_found_other": 1,
        "app_only": 1,
        "repeat_only": 2,
    }
    assert not result["shuffled"]["passed"]
    assert result["unanimous"] == {"picks": 6, "app_found": 4}
    with pytest.raises(ValueError, match="30 distinct"):
        repeatability.compare(original, edits | {"same": [5] * 30}, original)
    with pytest.raises(ValueError, match="Both presentation"):
        repeatability.compare(original, {"same": edits["same"]}, original)


def test_repeat_presentations_keep_all_trips_and_frozen_prefixes():
    from evals.selection import repeatability

    first = expansion.choices(reserve=True)
    repeats = repeatability.repeat_edits()
    assert first.keys() == repeats.keys()
    # The repeat edits alone determine these counts, irrespective of app order.
    output = [
        repeatability.compare(first[k]["primary"], row, list(range(1, 11)))
        for k, row in repeats.items()
    ]
    for label, totals in {
        "same": (56, 107, 149, 14),
        "shuffled": (47, 97, 135, 7),
    }.items():
        assert (
            tuple(
                sum(row[label][metric] for row in output)
                for metric in ("best_five", "shared_ten", "hits", "passed")
            )
            == totals
        )
    assert sum(row["unanimous"]["picks"] for row in output) == 80


def test_second_pass_repeat_edits_keep_their_locked_ten_and_all_trips():
    from evals.selection import repeatability

    original = contender_audit.answers()
    repeats = repeatability.repeat_edits(second_pass=True)
    assert original.keys() == repeats.keys() == contender_audit.manifest().keys()
    assert original.keys().isdisjoint(repeatability.repeat_edits())

    def prefix(key, row):
        first = {name: choices[:10] for name, choices in row.items()}
        return f'  "{key}": {json.dumps(first)}'

    lines = [prefix(k, row) for k, row in repeats.items()]
    locked = "{\n" + ",\n".join(lines) + "\n}\n"
    assert hashlib.sha256(locked.encode()).hexdigest() == (
        "533dac2a2ee511f674750c9432f6953f145ce0a7fd450b64dc6084367af93890"
    )
    output = [
        repeatability.compare(original[k]["primary"], row, list(range(1, 11)))
        for k, row in repeats.items()
    ]
    for label, totals in {
        "same": (56, 105, 155, 16),
        "shuffled": (50, 100, 149, 14),
    }.items():
        assert (
            tuple(
                sum(row[label][metric] for row in output)
                for metric in ("best_five", "shared_ten", "hits", "passed")
            )
            == totals
        )
    assert sum(row["unanimous"]["picks"] for row in output) == 81


def test_closest_suggestion_is_inside_review_budget_and_breaks_ties_by_rank():
    from evals.selection.misses import closest

    images = [[1, 0], [1, 0], [0, 1], [1, 0]]
    scenes = [[1, 0], [0, 1], [1, 0], [1, 0]]
    # Frame 3 would be a closer match, but it was outside the shortlist.
    assert closest(0, [2, 1], images, scenes) == 2
    assert closest(0, [1, 2], images, scenes) == 1
    assert closest(0, [2, 1, 3], images, scenes) == 3
    for invalid in ([], [1, 0]):
        with pytest.raises(ValueError, match="missed photo"):
            closest(0, invalid, images, scenes)


def test_pooled_recovery_can_hide_a_trip_that_failed():
    from evals.selection.travel_regression import summarize

    choices = list(range(1, 11))
    picks = choices[:8] + [42, 59]
    good = editor.measure(IDS, IDS, choices)
    missed = editor.measure(IDS, IDS, picks)
    summary = summarize({"one": good, "two": missed})
    assert summary["hits_in_30"] == 18
    assert summary["passed"] == 1
    assert summary["strongest_in_30"] == 10
    assert summary["reviews_for_pooled_90"] == 10
    assert summary["reviews_for_every_trip"] == 42
    assert summary["hits_by_trip"] == {"one": 10, "two": 8}
    for incomplete in (
        {},
        {"one": good | {"unscored": 1}},
        {"one": good | {"reviewed": 29}},
    ):
        with pytest.raises(ValueError, match="complete rankings"):
            summarize(incomplete)


@pytest.mark.parametrize("visual", [False, True])
def test_travel_controls_and_visual_replay_use_the_same_trips(
    monkeypatch, tmp_path, visual
):
    from evals.selection import travel_regression as replay

    photos = {
        f"z{i - 7:03}": [
            SimpleNamespace(image_id=f"{i}-{key}", filename=key) for key in IDS
        ]
        for i in range(53)
    }
    keys = list(photos)
    early, first, last, newest = (
        dict.fromkeys(group) for group in (keys[:8], keys[8:24], keys[24:40], keys[40:])
    )
    edit = list(range(1, 11))
    monkeypatch.setattr(editor, "inputs", lambda test: {})
    monkeypatch.setattr(editor_albums, "folders", lambda audit: early)
    monkeypatch.setattr(albums, "folders", lambda root, trips: trips)
    monkeypatch.setattr(albums, "manifest", lambda reserve: first)
    monkeypatch.setattr(contender_audit, "manifest", lambda: last)
    monkeypatch.setattr(replay.visual_audit, "manifest", lambda: newest)
    monkeypatch.setattr(
        editor, "load_trips", lambda group: {k: photos[k] for k in group}
    )
    monkeypatch.setattr(contender_audit, "orders", lambda *_: {})
    monkeypatch.setattr(editor, "choices", lambda test: dict.fromkeys(early, edit))
    monkeypatch.setattr(editor, "audit_choices", lambda: {})
    monkeypatch.setattr(
        expansion, "choices", lambda reserve: dict.fromkeys(first, {"primary": edit})
    )
    monkeypatch.setattr(
        contender_audit, "answers", lambda: dict.fromkeys(last, {"primary": edit})
    )
    monkeypatch.setattr(
        replay.visual_audit, "answers", lambda: dict.fromkeys(newest, {"primary": edit})
    )

    def rank(root, items, mode, criterion):
        return {k: [p.image_id for p in group] for k, group in items}

    monkeypatch.setattr(replay, "rank_060", rank)
    monkeypatch.setattr(replay, "rank_collections", rank)
    monkeypatch.setattr(
        replay.visual_audit,
        "visual_order",
        lambda root, _, group: rank(root, group.items(), "", ""),
    )
    plain = replay.run(visual=visual)
    monkeypatch.setattr(replay.editor_gallery, "_preview", lambda _, size: str(size))
    gallery = tmp_path / "replay.html"
    extra = replay.run(controls=True, gallery=gallery, visual=visual)
    assert len(plain) == 1 + visual
    assert len(extra) == 5 + len(replay.CRITERIA) + visual
    if visual:
        assert extra["SigLIP + Qwen"]["trips_33_to_45"]["trips"] == 13
    assert all(result == plain["SigLIP · 0.6.0"] for result in extra.values())
    count = 53 if visual else 40
    assert extra["Technical quality"]["all"]["hits_in_30"] == count * 10
    payload = gallery.read_text().split("const data=", 1)[1]
    data, _ = json.JSONDecoder().raw_decode(payload)
    assert data["replay"] and len(data["albums"]) == count
    assert data["albums"][0]["name"] == ("Trip 33" if visual else "Trip 17")
    assert data["albums"][-1]["name"] == "Original 8"
    for row in data["albums"]:
        assert row["picks"] == list(range(10))
        assert row["previews"] == ["320"] * 100
        assert row["orders"].keys() == extra.keys()
        assert "repeats" not in row

    def follow_ups(*, visual):
        ballots = {"same": list(range(1, 31)), "shuffled": list(range(21, 51))}
        return dict.fromkeys(keys[: 53 if visual else 40], ballots)

    monkeypatch.setattr(replay, "follow_up_edits", follow_ups)
    gallery = tmp_path / "follow-ups.html"
    repeated = replay.run(repeats=True, gallery=gallery, visual=visual)
    for method, result in repeated.items():
        assert result["repeats"]["app_against_each"]["primary"] == plain[method]["all"]
    payload = gallery.read_text().split("const data=", 1)[1]
    data, _ = json.JSONDecoder().raw_decode(payload)
    for row in data["albums"]:
        assert row["repeats"]["same"] == list(range(10))
        assert row["repeats"]["shuffled"] == list(range(20, 30))


def test_opening_replay_keeps_new_batches_and_historical_orders_separate(
    monkeypatch, tmp_path
):
    from evals.selection import travel_regression as replay

    early = list(editor.choices(test=True) | editor.audit_choices())

    def fake_trips(keys):
        return {
            k: [
                SimpleNamespace(image_id=f"{k}-{i:03}", filename=str(i))
                for i in range(100)
            ]
            for k in keys
        }

    def controls(root, model, photos):
        return {
            contender_audit.CANDIDATE: {
                k: [p.image_id for p in v] for k, v in photos.items()
            }
        }

    def combined(root, photos, *, control):
        assert control.keys() == photos.keys()
        return {
            replay.opening_audit.BASELINE: control,
            replay.opening_audit.CANDIDATE: {
                k: row[14::-1] + row[15:] for k, row in control.items()
            },
        }, {}

    monkeypatch.setattr(editor, "inputs", lambda test: fake_trips(early))
    monkeypatch.setattr(editor_albums, "folders", lambda audit: {})
    monkeypatch.setattr(editor, "load_trips", fake_trips)
    monkeypatch.setattr(contender_audit, "orders", controls)
    monkeypatch.setattr(replay.opening_audit, "orders", combined)
    monkeypatch.setattr(
        replay,
        "rank_060",
        lambda root, items, *_: controls(root, None, dict(items))[
            contender_audit.CANDIDATE
        ],
    )
    monkeypatch.setattr(replay.editor_gallery, "_preview", lambda *_: "")
    path = tmp_path / "replay.html"
    result = replay.run(opening=True, gallery=path)
    current = result[visual_audit.CANDIDATE]
    original = result[replay.opening_audit.BASELINE]
    assert current["all"]["trips"] == 76
    assert current["trips_46_to_57"]["trips"] == 12
    assert current["trips_58_to_68"]["trips"] == 11
    assert current["all"]["hits_by_trip"] == original["all"]["hits_by_trip"]
    repeated = current["repeats"]
    assert repeated["other_editors_against_primary"]["same"]["hits"] == 723
    assert repeated["other_editors_against_primary"]["shuffled"]["hits"] == 671
    assert repeated["primary_by_other_votes"][2]["picks"] == 372
    page, _ = json.JSONDecoder().raw_decode(path.read_text().split("const data=", 1)[1])
    assert len(page["albums"]) == 76
    album = page["albums"][0]
    assert album["name"] == "Trip 46"
    assert album["orders"][visual_audit.CANDIDATE][0] == 14
    assert album["orders"][replay.opening_audit.BASELINE][0] == 0


def test_full_replay_receives_only_photos_and_keeps_each_test_separate(
    monkeypatch, tmp_path
):
    from evals.selection import travel_regression as replay

    def photos(keys):
        return {
            k: [
                SimpleNamespace(image_id=f"{k}-{i:03}", filename=str(i))
                for i in range(100)
            ]
            for k in keys
        }

    def orders(root, trips):
        assert root == editor_albums.ROOT / "coverage-history"
        assert len(trips) == 91
        frames = {k: [p.image_id for p in v] for k, v in trips.items()}
        return {name: frames for name in replay.coverage_audit.METHODS}

    early = editor.choices(test=True) | editor.audit_choices()
    monkeypatch.setattr(editor, "inputs", lambda test: photos(early))
    monkeypatch.setattr(editor_albums, "folders", lambda audit: {})
    monkeypatch.setattr(editor, "load_trips", photos)
    monkeypatch.setattr(replay.coverage_audit, "orders", orders)
    monkeypatch.setattr(replay.editor_gallery, "_preview", lambda *_: "")
    path = tmp_path / "all.html"
    result = replay.run(coverage=True, gallery=path)
    assert result.keys() == replay.coverage_audit.METHODS.keys()
    for stats in result.values():
        assert stats["all"]["trips"] == 91
        assert stats["trips_69_to_83"]["trips"] == 15
        assert stats["all"] == stats["repeats"]["app_against_each"]["primary"]
    page, _ = json.JSONDecoder().raw_decode(path.read_text().split("const data=", 1)[1])
    assert len(page["albums"]) == 91
    assert page["albums"][0]["name"] == "Trip 69"


def test_locked_follow_up_edits_cover_all_trips():
    from evals.selection.travel_regression import follow_up_edits, summarize_repeats

    original = {
        k: {"primary": v}
        for k, v in (editor.choices(test=True) | editor.audit_choices()).items()
    }
    original.update(expansion.choices(reserve=True))
    original.update(contender_audit.answers())
    assert len(original) == 40
    assert follow_up_edits(visual=False).keys() == original.keys()
    original.update(visual_audit.answers())
    repeats = follow_up_edits(visual=True)
    assert len(repeats) == 53 and repeats.keys() == original.keys()
    ids = dict.fromkeys(original, IDS)
    result = summarize_repeats(ids, ids, original, repeats)
    assert result["other_editors_against_primary"]["same"]["hits"] == 504
    assert result["other_editors_against_primary"]["shuffled"]["hits"] == 467
    assert result["primary_by_other_votes"][2]["picks"] == 265


def test_repeated_travel_replay_keeps_every_exact_primary_choice():
    from evals.selection.travel_regression import summarize_repeats

    albums = {"a": IDS[::-1], "b": IDS}
    rankings = {"a": IDS, "b": IDS}
    choices = {"primary": [1, 2, 3, 4, 5, 6, 7, 8, 30, 31]}
    primary = {"a": choices, "b": choices}
    repeats = {
        "a": {"same": list(range(1, 31)), "shuffled": list(range(2, 32))},
        "b": {"same": list(range(1, 31)), "shuffled": list(range(25, 55))},
    }
    stats = summarize_repeats(albums, rankings, primary, repeats)
    each = stats["app_against_each"]
    assert each["primary"]["hits_in_30"] == 18
    assert each["same"]["hits_in_30"] == 20
    assert each["shuffled"]["hits_in_30"] == 16
    assert stats["passed_all_three"] == 1
    assert stats["primary_by_other_votes"] == {
        0: {"picks": 2, "hits": 1},
        1: {"picks": 11, "hits": 10},
        2: {"picks": 7, "hits": 7},
    }
    comparison = stats["other_editors_against_primary"]
    assert comparison["same"]["hits"] == 18
    assert comparison["shuffled"]["hits"] == 11
    with pytest.raises(ValueError, match="same trips"):
        summarize_repeats(albums, rankings, primary, {"a": repeats["a"]})
    repeats["b"]["same"][-1] = 1
    with pytest.raises(ValueError, match="30 distinct"):
        summarize_repeats(albums, rankings, primary, repeats)


def test_same_app_order_against_all_three_edits():
    from evals.selection import repeatability

    edits = {"same": list(range(22, 52)), "shuffled": list(range(30, 60))}
    result = repeatability.app_comparison(
        {"trip": IDS[::-1]},
        {"trip": IDS},
        {"trip": {"primary": list(range(1, 11))}},
        {"trip": edits},
    )
    assert {k: v["total"]["hits"] for k, v in result.items()} == {
        "primary": 10,
        "same": 9,
        "shuffled": 1,
    }
    assert all(v["total"]["reviewed"] == 30 for v in result.values())


def test_presentation_compares_only_switched_positions_and_exclusive_picks():
    import numpy as np

    from evals.selection import presentation

    voted = np.zeros((1, 2, 100), dtype=bool)
    voted[0, 0, [0, 1, 2, 3]] = True
    voted[0, 1, [1, 4]] = True
    second = np.zeros_like(voted)
    second[0, 0, [0, 1, 3, 4]] = True
    second[0, 1, [2, 3]] = True
    result = presentation.compare(voted, second)
    assert result["selected"] == 1
    assert result["disagreements"] == 3
    assert presentation.compare(voted[:, ::-1], second[:, ::-1]) == result
    with pytest.raises(ValueError, match="No matching"):
        presentation.compare(voted, second, eligible=np.zeros_like(second))


def test_presentation_audit_excludes_tests_and_the_four_sheet_pilot():
    from evals.selection import presentation

    result = presentation.audit()
    assert result["trips"] == 141
    assert result["second_page"]["selected"] == 369
    assert result["second_page"]["disagreements"] == 564
    assert result["second_page_strongest"]["selected"] == 161
    assert result["later_row_same_page"]["selected"] == 209
    extra = presentation.audit(extra_training=True)
    assert extra["trips"] == 96
    assert extra["second_page"]["selected"] == 230
    assert extra["second_page"]["disagreements"] == 366


def test_longer_development_edits_exclude_tests_and_amsterdam():
    from evals.selection import repeatability

    longer = repeatability.development_shortlists()
    assert (
        not (
            {"ams", "ist", "nyc"}
            | expansion.choices(reserve=True).keys()
            | contender_audit.manifest().keys()
            | editor.audit_choices().keys()
        )
        & longer.keys()
    )
    comparison = repeatability.development_comparison()
    assert comparison["trips"] == 141
    assert comparison["totals"]["primary"] == {
        "hits_at_5": 468,
        "hits_at_10": 966,
        "hits_at_30": 1331,
        "passed": 123,
    }
    assert comparison["totals"]["repeat"] == {
        "hits_at_5": 419,
        "hits_at_10": 852,
        "hits_at_30": 1245,
        "passed": 97,
    }


def test_second_long_edit_uses_the_same_unique_trips_and_references():
    from evals.selection import repeatability

    original = repeatability.development_shortlists()
    second = repeatability.development_shortlists(shuffled=True)
    assert second.keys() == original.keys()
    assert sum(len(set(v).intersection(original[k])) for k, v in second.items()) == 3106
    result = repeatability.development_comparison(shuffled=True)
    assert result["trips"] == 141
    assert result["totals"]["primary"] == {
        "hits_at_5": 426,
        "hits_at_10": 861,
        "hits_at_30": 1277,
        "passed": 101,
    }
    assert result["totals"]["repeat"] == {
        "hits_at_5": 483,
        "hits_at_10": 979,
        "hits_at_30": 1302,
        "passed": 114,
    }


def test_second_pass_needs_more_exact_hits_at_the_same_cost_and_no_short_edit_loss():
    from evals.selection import contender_audit as audit

    before = dict(
        hits=7, reviewed=30, unscored=0, passed=1, five_best_in_five=2, hits_in_ten=4
    )

    def accepts(**changes):
        return audit.decision(
            {
                audit.BASELINE: {"total": before},
                audit.CANDIDATE: {"total": before | {"hits": 8} | changes},
            }
        )

    assert accepts()
    assert not accepts(hits=7)
    assert not accepts(unscored=1)
    assert not accepts(reviewed=31)
    for metric in ("passed", "five_best_in_five", "hits_in_ten"):
        assert not accepts(**{metric: before[metric] - 1})


@pytest.mark.parametrize("source", ["development", "audit_trips"])
def test_visual_audit_rejects_reused_city_contributors(monkeypatch, source):
    trip = next(iter(visual_audit.manifest().values()))
    old = {"city": {"credit": trip["credit"], "collection": "other"}}
    monkeypatch.setattr(editor_albums, source, lambda: old)
    with pytest.raises(ValueError, match="contributor"):
        visual_audit.manifest()


def test_visual_audit_rejects_reused_collections_and_source_rows(monkeypatch):
    trip = next(iter(visual_audit.manifest().values()))
    with monkeypatch.context() as patch:
        patch.setattr(visual_audit, "BLIND", {"city": ("old", trip["collection"])})
        with pytest.raises(ValueError, match="collection"):
            visual_audit.manifest()
    earlier = supplement.manifest()
    next(iter(earlier.values()))["rows"][0] = trip["rows"][0]
    monkeypatch.setattr(supplement, "manifest", lambda: earlier)
    with pytest.raises(ValueError, match="source rows"):
        visual_audit.manifest()


@pytest.mark.parametrize(
    "audit, key", [(contender_audit, "z017"), (visual_audit, "z033")]
)
def test_new_benchmark_locks_rankings_before_accessing_reference(
    tmp_path, monkeypatch, audit, key
):
    trips = {key: [SimpleNamespace(image_id=photo) for photo in IDS]}
    events = []
    monkeypatch.setattr(audit, "manifest", lambda: {})
    monkeypatch.setattr(editor, "load_trips", lambda _: trips)

    def rank(*_):
        events.append("all ranked")
        return {
            audit.BASELINE: {key: IDS[::-1]},
            audit.CANDIDATE: {key: IDS},
            audit.CONTROL: {key: IDS[::-1]},
        }

    def reveal():
        assert events == ["all ranked"]
        return {key: {"primary": list(range(1, 11))}}

    monkeypatch.setattr(audit, "orders", rank)
    monkeypatch.setattr(audit, "answers", reveal)
    result = audit.run(tmp_path)
    assert result["passed_release_checks"]
    assert result["scores"][audit.CANDIDATE]["total"]["hits"] == 10


def test_miss_review_is_private_escapes_payload_and_refuses_to_replace(tmp_path):
    from evals.selection.misses import write_review

    path = tmp_path / "miss.html"
    write_review(path, [{"file": "</script><script>1</script>"}])
    report = path.read_text(encoding="utf-8")
    assert report.count("</script>") == 1
    assert "0.6.1 · Trips 1–16" in report
    latest = tmp_path / "latest.html"
    write_review(latest, [], second_pass=True)
    assert "0.6.2 · Trips 17–32" in latest.read_text()
    assert r"\u003c/script>" in report
    with pytest.raises(FileExistsError):
        write_review(path, [])
    assert path.read_text(encoding="utf-8") == report
    with pytest.raises(ValueError, match="HTML"):
        write_review(tmp_path / "miss.jpg", [])
