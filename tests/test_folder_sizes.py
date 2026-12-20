"""Verify the small folders and extensions without downloading any photos."""

from collections import Counter
import hashlib
import json
from types import SimpleNamespace

import pytest

from evals.selection import folder_sizes as sizes
from evals.selection import scale, supplement


def test_sizes_use_original_training_contributors_and_folds():
    rows = sizes.manifest()
    old = scale.manifest()
    selected = {k: old[k] for k in rows}
    assert len(selected) == len({row["region"] for row in selected.values()}) == 30
    assert Counter(supplement.folds(selected).values()) == dict.fromkeys(range(5), 6)
    assert Counter(r["license"] for r in selected.values()) == {
        "CC BY": 22,
        "CC BY-SA": 8,
    }
    assert len({i for r in rows.values() for i in r["rows"]}) == 2040
    assert sizes.sample("v014") == [
        9,
        12,
        14,
        17,
        23,
        27,
        38,
        40,
        46,
        53,
        59,
        69,
        71,
        72,
        73,
        90,
    ]


def test_extension_cannot_include_old_or_reused_photos():
    rows = sizes.manifest()
    rows["v014"]["rows"][0] = scale.manifest()["v014"]["rows"][0]
    rows["v014"]["rows"].sort()
    with pytest.raises(ValueError, match="unused"):
        sizes.validate(rows)
    rows["v014"]["rows"] = rows["v015"]["rows"]
    with pytest.raises(ValueError, match="unused"):
        sizes.validate(rows)


def test_extension_rejects_non_training_keys_or_already_recorded_collections():
    rows = sizes.manifest()
    rows["v014"]["small"] = rows["v015"]["collection"]
    with pytest.raises(ValueError, match="repeated"):
        sizes.validate(rows)
    rows["z083"] = rows.pop("v014")
    with pytest.raises(ValueError, match="training"):
        sizes.validate(rows)


def test_small_copy_is_checked_and_never_merged(tmp_path):
    old = tmp_path / "original"
    old.mkdir()
    contents = sorted(
        [bytes([i]) for i in range(100)], key=lambda b: hashlib.sha256(b).hexdigest()
    )
    for i, photo in enumerate(contents, 1):
        (old / f"{i:03}.jpg").write_bytes(photo)
    chosen = [contents[i] for i in sizes.sample("v014")]
    digest = hashlib.sha256(
        "\n".join(hashlib.sha256(b).hexdigest() for b in chosen).encode()
    ).hexdigest()
    dest = tmp_path / "small"
    with pytest.raises(ValueError, match="altered photos"):
        sizes._small("v014", old, dest, "0" * 64)
    assert not dest.exists()
    sizes._small("v014", old, dest, digest)
    assert [f.read_bytes() for f in sorted(dest.iterdir())] == chosen
    with pytest.raises(FileExistsError):
        sizes._small("v014", old, dest, digest)
    # The default guard for an original 100-photo trip stays in place.
    with pytest.raises(ValueError, match="altered photos"):
        sizes.verify(dest, digest)


def test_edits_keep_both_original_tens_and_the_new_blind_choices():
    keys = set(sizes.manifest())
    edits = sizes.edits(keys)
    assert sizes.agreement(edits) == {
        "16": {"opening": 16, "full": 44, "at_least_90": 15},
        "100": {"opening": 90, "full": 183, "at_least_90": 1},
        "168": {"opening": 146, "full": 321, "at_least_90": 0},
    }
    original = scale.training()[1]
    for k in keys:
        for size in sizes.SIZES:
            for name in sizes.EDITORS:
                picks = edits[k][str(size)][name]
                result = sizes.measure(size, picks, picks)
                assert result["hits"] == {16: 2, 100: 10, 168: 17}[size]
                if size == 100:
                    assert picks == original[k][name][:10]
    with pytest.raises(ValueError, match="trips"):
        sizes.edits(keys - {"v014"})


def test_strict_limits_and_unscored_choices_count_as_misses():
    order = list(range(1, 17))
    assert sizes.measure(16, [1, 4], order)["passed"]
    missed = sizes.measure(16, [5, 1], order)
    assert missed["reviewed"] == 4 and missed["required_rank"] == 5
    assert not missed["passed"] and missed["hits"] == 1
    assert missed["same_size_hits"] == 1 and missed["opening_hits"] == 0
    failed = sizes.measure(16, [5, 1], order[:4])
    assert failed["unscored"] == 12 and failed["pick_ranks"] == [None, 1]
    assert not failed["passed"] and failed["required_rank"] is None

    order = list(range(1, 169))
    for pos in (50, 51):
        trial = sizes.measure(168, [*order[:15], pos, 168], order)
        assert trial["reviewed"] == 50 and trial["required_rank"] == pos
        assert trial["opening_hits"] == 8 and trial["same_size_hits"] == 15
        assert trial["passed"] == (pos == 50)


def test_invalid_positions_and_changed_protected_opening_are_rejected():
    for picks in ([1, 1], [True, 2], [0, 3], [1, 17], [1]):
        with pytest.raises(ValueError):
            sizes.measure(16, picks, [])
    for order in ([1, 1], [1, 17], [2, False]):
        with pytest.raises(ValueError):
            sizes.measure(16, [1, 2], order)
    choices = {"v014": sizes.edits(set(sizes.manifest()))["v014"]}
    orders = {
        "v014": {
            str(n): {mode: list(range(1, n + 1)) for mode in sizes.MODES}
            for n in sizes.SIZES
        }
    }
    totals = sizes.compare(choices, orders, details=True)
    assert totals["16"]["apple"]["primary"]["trips"]["v014"]["pick_ranks"] == [4, 10]
    orders["v014"]["168"]["apple-scenes"].reverse()
    with pytest.raises(ValueError, match="protected opening"):
        sizes.compare(choices, orders)
    del orders["v014"]["168"]["apple-scenes"]
    with pytest.raises(ValueError, match="methods"):
        sizes.compare(choices, orders)


def test_gallery_reuses_previews_and_maps_moved_positions(tmp_path, monkeypatch):
    from evals.selection import editor_gallery

    orders = {
        "trip": {
            str(n): {mode: list(range(n, 0, -1)) for mode in sizes.MODES}
            for n in sizes.SIZES
        }
    }
    choices = {
        "trip": {
            str(n): {name: list(range(1, (n + 5) // 10 + 1)) for name in sizes.EDITORS}
            for n in sizes.SIZES
        }
    }
    photos = [SimpleNamespace(image_id=str(i), filename=f"{i}.jpg") for i in range(168)]
    source = {16: photos[30:46], 100: photos[10:110], 168: photos}
    monkeypatch.setattr(sizes, "manifest", lambda: {"trip": {}})
    monkeypatch.setattr(sizes, "prepare", lambda _: None)
    monkeypatch.setattr(sizes, "edits", lambda _: choices)
    monkeypatch.setattr(sizes, "rankings", lambda: orders)
    monkeypatch.setattr(sizes, "folders", lambda n: tmp_path / str(n))
    monkeypatch.setattr(
        sizes, "discover_images", lambda folder, strict: source[int(folder.parent.name)]
    )
    monkeypatch.setattr(editor_gallery, "_preview", lambda photo, size: photo.filename)
    target = tmp_path / "example.html"
    sizes.gallery(target)
    payload = target.read_text().split("const data=", 1)[1]
    album = json.JSONDecoder().raw_decode(payload)[0]["albums"][0]
    assert len(album["previews"]) == 168
    assert album["subsets"]["16"]["picks"] == [30, 31]
    assert album["subsets"]["100"]["orders"]["Scene coverage"][0] == 109
    assert album["subsets"]["168"]["panel"][1][0] == 0
    with pytest.raises(ValueError, match="new HTML"):
        sizes.gallery(target)
    orders["trip"]["16"]["apple"].pop()
    with pytest.raises(ValueError, match="complete rankings"):
        sizes.gallery(tmp_path / "missing.html")


def test_frozen_rankings_match_all_three_held_fold_comparisons():
    actual = sizes.replay(details=True)
    expected = {
        ("16", "apple"): ((7, 12, 25, 7, 11, 16), (3, 10, 23, 6, 11, 16)),
        ("16", "apple-siglip-qwen"): (
            (14, 35, 50, 20, 3, 14),
            (13, 30, 45, 15, 4.5, 14),
        ),
        ("16", "apple-scenes"): ((14, 35, 52, 22, 3.5, 12), (13, 30, 47, 18, 4, 12)),
        ("100", "apple"): ((14, 39, 107, 0, 86.5, 98), (14, 38, 106, 0, 82.5, 98)),
        ("100", "apple-siglip-qwen"): (
            (64, 154, 246, 15, 31, 82),
            (65, 145, 242, 11, 34, 76),
        ),
        ("100", "apple-scenes"): (
            (64, 154, 261, 20, 22.5, 70),
            (65, 145, 249, 16, 30, 57),
        ),
        ("168", "apple"): ((23, 79, 187, 0, 150.5, 167), (25, 82, 193, 0, 155, 164)),
        ("168", "apple-siglip-qwen"): (
            (112, 247, 412, 4, 77.5, 111),
            (99, 241, 404, 4, 75.5, 114),
        ),
        ("168", "apple-scenes"): (
            (112, 247, 432, 7, 60.5, 113),
            (99, 241, 418, 8, 67, 130),
        ),
    }
    fields = (
        "opening_hits",
        "same_size_hits",
        "hits",
        "passed",
        "median_required_rank",
        "all_pass_at",
    )
    for (n, method), counts in expected.items():
        editors = actual[n][method]
        for name, row in zip(sizes.EDITORS, counts, strict=True):
            result = editors[name]
            assert tuple(result[key] for key in fields) == row
            assert result["unscored"] == 0
            assert len(result["trips"]) == 30
            assert result["reviewed"] == 30 * (int(n) * 3 // 10)
            assert result["pick_count"] == 30 * ((int(n) + 5) // 10)
            assert result["opening_count"] == 30 * max(1, int(n) // 20)
