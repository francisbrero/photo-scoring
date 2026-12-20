"""Exercise the same folder reader as a desktop or CLI keeper test."""

import json

import pytest

from evals.selection import replay_folders, travel_regression
from photo_score.ingestion.discover import discover_images
from photo_score.triage.reference import folder_keepers


def sample(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    for i in range(100):
        (source / f"{i}.jpg").write_bytes(f"frame-{i}".encode())
    photos = discover_images(source, strict=True)
    order = sorted(p.image_id for p in photos)
    edits = {"z033": {"primary": list(range(21, 31))}}
    repeats = {"z033": {"same": list(range(26, 56)), "shuffled": list(range(31, 61))}}
    rankings = {method: {"z033": order} for method in replay_folders.METHODS}
    groups = {name: {} for name in replay_folders.GROUPS}
    groups["trips_33_to_45"] = {"z033": {}}
    return groups, {"z033": photos}, edits, repeats, rankings


def test_replay_copies_only_first_ten_and_reports_exact_matches(tmp_path):
    output = tmp_path / "test"
    args = sample(tmp_path)
    replay_folders.write(output, *args)
    album = output / "Trips 33-45"
    photos = discover_images(album / "Photos", strict=True)
    assert len(photos) == 100
    ids = sorted(p.image_id for p in photos)
    assert set(folder_keepers(photos, album / "AI picks")) == set(ids[20:30])
    assert set(folder_keepers(photos, album / "Second edit")) == set(ids[25:35])
    assert set(folder_keepers(photos, album / "Shuffled edit")) == set(ids[30:40])
    html = (output / "START.html").read_text("utf-8")
    index = json.loads(html.split("const results=", 1)[1].splitlines()[0])
    assert list(index) == ["Trips 33-45"]
    scores = index["Trips 33-45"]["Trip-33"]
    assert set(scores) == set(replay_folders.METHODS.values())
    assert scores["apple-siglip-qwen"] == {
        "AI picks": 10,
        "Second edit": 5,
        "Shuffled edit": 0,
    }
    assert str(tmp_path) not in html
    assert "--per-folder" in html
    with pytest.raises(FileExistsError):
        travel_regression.run(replay_folders=output)
    pick = next((album / "AI picks").rglob("*.jpg"))
    original = album / "Photos" / "Trip-33" / pick.name
    assert original.read_bytes() == pick.read_bytes()
    assert not pick.samefile(original)
    assert all(not original.samefile(p.file_path) for p in args[1]["z033"])


def test_failed_replay_does_not_publish_partial_data(tmp_path):
    output = tmp_path / "test"
    args = sample(tmp_path)
    args[1]["z033"][-1].file_path.write_bytes(b"replaced")
    with pytest.raises(ValueError, match="source photo changed"):
        replay_folders.write(output, *args)
    assert not output.exists()
    assert sorted(tmp_path.iterdir()) == [tmp_path / "source"]


def test_new_replay_can_stand_alone_and_skips_aggregate_group(tmp_path):
    output = tmp_path / "test"
    _, photos, edits, repeats, rankings = sample(tmp_path)

    def rename(rows):
        return {"z046": rows["z033"]}

    trips = rename(photos)
    replay_folders.write(
        output,
        {"trips_46_to_57": trips, "all": trips},
        trips,
        rename(edits),
        rename(repeats),
        {name: rename(row) for name, row in rankings.items()},
    )
    assert sorted(p.name for p in output.iterdir()) == ["START.html", "Trips 46-57"]
    assert len(list((output / "Trips 46-57/Photos/Trip-46").glob("*.jpg"))) == 100
    with pytest.raises(ValueError, match="2,000-photo"):
        replay_folders.write(
            tmp_path / "too-big", {"trips_46_to_57": list(range(21))}, {}, {}, {}, {}
        )


def test_replay_refuses_incomplete_or_reused_trips(tmp_path):
    output = tmp_path / "test"
    args = sample(tmp_path)
    with pytest.raises(ValueError, match="outside the source"):
        replay_folders.write(tmp_path / "source" / "test", *args)
    args[0]["first_eight"]["z033"] = {}
    with pytest.raises(ValueError, match="one group"):
        replay_folders.write(output, *args)
    assert not output.exists()


def test_scene_replay_has_four_modes_and_no_changes_to_old_tests(tmp_path):
    from evals.selection.coverage_audit import METHODS

    _, images, edits, repeats, rankings = sample(tmp_path)
    new = tmp_path / "new"
    new.mkdir()
    for i in range(100):
        (new / f"{i}.jpg").write_bytes(f"new-frame-{i}".encode())
    images["z069"] = discover_images(new, strict=True)
    order = next(iter(rankings.values())) | {
        "z069": sorted(p.image_id for p in images["z069"])
    }
    output = tmp_path / "test"
    replay_folders.write(
        output,
        {"trips_33_to_45": ["z033"], "trips_69_to_83": ["z069"]},
        images,
        edits | {"z069": edits["z033"]},
        repeats | {"z069": repeats["z033"]},
        {k: order for k in METHODS},
        methods=METHODS,
    )
    html = (output / "START.html").read_text("utf-8")
    index = json.loads(html.split("const results=", 1)[1].splitlines()[0])
    assert list(index) == ["Trips 69-83", "Trips 33-45"]
    scores = index["Trips 69-83"]["Trip-69"]
    assert set(scores) == set(METHODS.values())
    assert scores["apple-scenes"]["AI picks"] == 10
    assert "apple-scenes" not in replay_folders.METHODS.values()
