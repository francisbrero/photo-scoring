"""Verify the frozen public source list without retrieving any photographer data."""

import base64
import csv
import json
import zlib
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image, ImageChops

from evals.selection import views
from evals.shoots import assignments, briefs, editor, landscapes, prepare, transfer
from evals.shoots.__main__ import run
from evals.shoots.projects import (
    DENSE,
    LATER,
    NEIGHBORS,
    PROFILE,
    SHEET_STUDIES,
    commitment,
)
from photo_score.inference.local import apple, curator
from photo_score.ingestion.discover import discover_images
from photo_score.storage.cache import Cache


def test_brief_ranking_uses_average_ranks_and_content_order():
    visual = {"d": 1, "b": 2, "c": 3, "a": 4, "e": 5}
    topic = {"a": 1, "d": 2, "c": 3, "b": 4, "e": 5}
    # b has two fewer visual ranks and three more relevance ranks than a.
    assert briefs.order(visual, topic) == list("ecabd")
    assert briefs.order(dict.fromkeys(visual, 1.0), topic) == list("ebcda")
    with pytest.raises(ValueError, match="whole collection"):
        briefs.order(visual, {"a": 3.0})


def test_permutations_include_identity_and_never_reuse_a_brief():
    ids = list("abcdefghij")
    keys = list(briefs.BRIEFS)
    orders = {
        k: {
            "unguided": ids[::-1],
            **{name: ids if k == name else ids[::-1] for name in keys},
        }
        for k in keys
    }
    summary = briefs.measure(orders, {name: ["a"] for name in keys})
    assert summary["matched"] == 6 and summary["unguided"] == 0
    assert summary["permutations"] == 720 and summary["at_least_as_good"] == 1
    assert summary["mean"] == 1


def test_source_sheets_cover_all_prints_and_have_no_overlapping_bounds():
    root = Path(prepare.__file__).parent
    sheets = json.loads(prepare.verified(root / "sheets.json", prepare.SHEETS))
    captions = {k: set() for k in prepare.SHOOTS}
    assert len({s["sha256"] for s in sheets}) == len(sheets) == 28
    assert sum(s["size"] for s in sheets) == 81968641
    for sheet in sheets:
        assert sheet["url"].startswith("https://")
        used = []
        study = captions[sheet["shoot"]]
        for name, x, y, right, bottom in sheet["boxes"]:
            assert name not in study
            study.add(name)
            assert min(right - x, bottom - y) >= 155
            for a, b, c, d in used:
                assert right <= a or bottom <= b or x >= c or y >= d
            used.append((x, y, right, bottom))

    text = prepare.verified(root / "prints.tsv", prepare.PRINTS)
    rows = list(csv.DictReader(text.decode().splitlines(), delimiter="\t"))
    assert len(rows) == len({r["print_url"] for r in rows}) == 42
    expected = {"bicycles": 9, "pavement": 8, "lully": 11, "gallery": 14}
    for album, (_, count) in prepare.SHOOTS.items():
        chosen = {r["caption"] for r in rows if r["shoot"] == album}
        assert len(chosen) == expected[album] and chosen < captions[album]
        assert len(captions[album]) == count


def test_crop_excludes_borders_captions_and_metadata():
    source = Image.linear_gradient("L").convert("RGB")
    source.info["comment"] = "print number 1"
    data = prepare.crop(source, [4, 10, 120, 125])
    with Image.open(BytesIO(data)) as cropped:
        assert not cropped.info
        expected = source.crop((6, 12, 118, 123))
        assert cropped.size == expected.size
        assert ImageChops.difference(cropped, expected).getbbox() is None
    for box in ([-1, 0, 9, 10], [1, 1, 7, 5], [0, 0, 1000, 30]):
        with pytest.raises(ValueError):
            prepare.crop(source, box)
    with Image.open(BytesIO(prepare.crop(source, [4, 10, 120, 125], 90))) as upright:
        expected = source.crop((6, 12, 118, 123)).transpose(Image.Transpose.ROTATE_270)
        assert ImageChops.difference(upright, expected).getbbox() is None
    with pytest.raises(ValueError, match="turn"):
        prepare.crop(source, [4, 10, 120, 125], 3)


def test_embedded_jpegs_use_the_same_geometry_and_exclude_page_text():
    buf = BytesIO()
    buf.write(b"caption A")
    ranges = []
    for dimensions, color in [((54, 37), "red"), ((72, 48), "yellow")]:
        begin = buf.tell()
        Image.new("RGB", dimensions, color).save(buf, "JPEG")
        ranges.append([begin, buf.tell()])
        buf.write(b"other label")
    start = buf.tell()
    buf.write(zlib.compress(b"test profile"))
    page = {
        "boxes": [["left", 0, 0, 54, 37], ["right", 54, 0, 108, 37]],
        "jpeg_ranges": ranges,
        "icc_range": [start, buf.tell()],
    }
    with prepare.sheet_image(buf.getvalue(), page) as sheet:
        assert sheet.size == (108, 37)
        assert sheet.info["icc_profile"] == b"test profile"
        assert sheet.getpixel((53, 12))[1] < 5
        assert sheet.getpixel((54, 12))[1] > 250
        with Image.open(BytesIO(prepare.crop(sheet, [54, 0, 108, 37], 90))) as cell:
            assert cell.size == (33, 50)
            assert not cell.info
    with pytest.raises(ValueError):
        prepare.sheet_image(buf.getvalue(), {**page, "jpeg_ranges": ranges[:1]})


def test_lossless_pdf_stream_requires_exact_rgb_dimensions():
    pixels = bytes(range(18))
    payload = zlib.compress(pixels)
    raw = b"before" + payload + b"after"
    span = [6, 6 + len(payload), 3, 2]
    with prepare.embedded_photo(raw, span) as image:
        assert image.size == (3, 2) and image.tobytes() == pixels
    for stop, width in [
        (span[1], 0),
        (span[1], 2),
        (span[1], 4),
        (span[1] - 1, 3),
        (span[1] + 1, 3),
    ]:
        with pytest.raises(ValueError):
            prepare.embedded_photo(raw, [6, stop, width, 2])


def test_split_jpeg_tiles_are_joined_before_inset_and_rotation():
    buf = BytesIO()
    strips = []
    for row, color in [(0, "red"), (12, "cyan")]:
        buf.write(b"caption")
        start = buf.tell()
        Image.new("RGB", (18, 12), color).save(buf, "JPEG")
        strips.append([start, buf.tell(), 0, row])
    page = {"boxes": [["photo", 0, 0, 15, 24]], "jpeg_strips": strips}
    with (
        prepare.sheet_image(buf.getvalue(), page) as sheet,
        Image.open(BytesIO(prepare.crop(sheet, [0, 0, 15, 24], 90))) as cell,
    ):
        assert cell.size == (20, 11)
        assert cell.getpixel((9, 3))[1] > 250
        assert cell.getpixel((10, 3))[1] < 5


def test_editor_counts_agreement_from_ranked_prefix_without_switch_flag(tmp_path):
    for n in range(10):
        Image.new("RGB", (10, 10), (n, 64, 128)).save(tmp_path / f"{n}.png")
    photos = discover_images(tmp_path)
    ids = sorted(p.image_id for p in photos)
    rows = {"first": ids, "last": ids[::-1]}
    with (
        patch.object(editor, "inputs", return_value={"shoot": photos}),
        patch.object(editor, "orders", return_value=(rows, False)),
        patch.object(editor, "answers", return_value={"shoot": ids[:2]}),
    ):
        results = editor.compare(tmp_path, {"shoot": [1, 3, 10]})
    assert results["shoot"] == {
        "budget": 3,
        "photographer_picks": 2,
        "editor_hits": 1,
        "shared_with_editor": {"first": 2, "last": 1},
    }


def test_editor_panels_and_choices_use_the_same_unmarked_content_order(tmp_path):
    for n in range(26):
        Image.new("RGB", (10, 10), (n, 64, 128)).save(tmp_path / f"{n}.png")
    photos = discover_images(tmp_path)
    ordered = sorted(photos, key=lambda x: x.image_id)
    directory = tmp_path / "panels"
    editor.panels(photos[::-1], directory)
    assert sorted(p.name for p in directory.iterdir()) == ["001.png", "026.png"]
    for start in [0, 25]:
        with (
            Image.open(directory / f"{start + 1:03d}.png") as panel,
            Image.open(ordered[start].file_path) as image,
        ):
            assert panel.size == (1400, 1400 if start == 0 else 280)
            assert panel.getpixel((140, 124)) == image.getpixel((0, 0))
            assert not panel.info
    valid = [1, 2, 3, 4, 5, 6, 26]
    assert editor.selected(photos, valid) == {ordered[n - 1].image_id for n in valid}
    for invalid in (
        valid[:-1],
        valid[::-1],
        [1] * 7,
        [0, *valid[1:]],
        [True, *valid[1:]],
        [*valid[:-1], 27],
    ):
        with pytest.raises(ValueError, match="exact budget"):
            editor.selected(photos, invalid)
    with (
        patch.object(editor, "inputs", return_value={"case": photos}),
        pytest.raises(ValueError, match="every project"),
    ):
        editor.compare(tmp_path, {})


@pytest.mark.parametrize(
    ("study", "counts"),
    [
        (assignments.FIRST, {"clarke": 9, "rainbird": 8, "wright": 10}),
        (assignments.CONFIRMATION, {"cromie": 8, "baskerville": 8, "davis": 10}),
        (NEIGHBORS, {"case-a": 7, "case-b": 8, "case-c": 9, "case-e": 12}),
        (LATER, {"caldwell": 10, "davis": 6}),
        (PROFILE, {"ballot": 10, "shadow": 6, "studio": 8, "town": 10}),
        (DENSE, {"trial-a": 7, "trial-b": 7, "trial-c": 12, "trial-d": 12}),
    ],
)
def test_published_inputs_pin_the_entire_set_and_orders(study, counts):
    projects = study.projects()
    captions = {}
    assert set(projects).isdisjoint(briefs.BRIEFS)
    for name, group in projects.items():
        if study in (NEIGHBORS, LATER, DENSE, PROFILE):
            assert "brief" not in group
        else:
            assert 4 < len(group["brief"].split()) < 20
        used = set()
        for page in group["sources"]:
            assert page["url"].startswith("https://") and page["shoot"] == name
            cells = {row[0] for row in page["boxes"]}
            assert len(cells) == len(page["boxes"]) and not used & cells
            assert set(page.get("clockwise", {})) <= cells
            if "jpeg_ranges" in page:
                assert len(page["jpeg_ranges"]) == len(cells)
                for start, stop, *size in [*page["jpeg_ranges"], page["icc_range"]]:
                    assert 0 <= start < stop <= page["size"]
                    if size:
                        assert study is LATER and name == "davis"
                        assert size == [256, 171]
            if "jpeg_strips" in page:
                strips = page["jpeg_strips"]
                assert len(strips) == (2 if name == "case-a" else 1) * len(cells)
                for start, stop, x, y in strips:
                    assert 0 <= start < stop <= page["size"]
                    assert x >= 0 and y >= 0
            used.update(cells)
        assert len(used) == group["count"]
        captions[name] = {caption: caption for caption in used}
    selections = study.references(captions)
    assert {name: len(set(ids)) for name, ids in selections.items()} == counts
    assert sum(map(len, selections.values())) == sum(counts.values())
    committed = json.loads(study.file("orders.json").read_text())
    if study in (NEIGHBORS, LATER, DENSE, PROFILE):
        committed = {"all": committed}
    else:
        assert set(committed) == {"curator", "apple-curator"}
    if study is DENSE:
        frozen = json.loads(study.file("desktop.json").read_text())
        assert set(frozen) == {study.prefix}
        committed["desktop"] = frozen[study.prefix]
    for order in committed.values():
        assert order.keys() == counts.keys()
        assert all(len(bytes.fromhex(value)) == 32 for value in order.values())


@pytest.mark.parametrize(("study", "budget"), [(NEIGHBORS, 131), (DENSE, 299)])
def test_blind_editor_uses_exact_review_budget_per_shoot(study, budget):
    projects = SHEET_STUDIES[study.prefix].projects()
    choices = editor.saved_choices(study.prefix)
    assert projects.keys() == choices.keys()
    assert sum(len(v) for v in choices.values()) == budget
    for key, numbers in choices.items():
        n = projects[key]["count"]
        assert len(numbers) == 3 * n // 10
        assert (
            numbers == sorted(set(numbers)) and 1 <= min(numbers) <= max(numbers) <= n
        )


def test_assignment_freeze_never_accesses_the_selections(tmp_path):
    orders = {"shoot": {"unguided": list("abc")}}
    with (
        patch.object(assignments, "rank", return_value=orders),
        patch.object(assignments.Study, "references", side_effect=AssertionError),
        patch.object(assignments.Study, "prepare", side_effect=AssertionError),
    ):
        frozen = assignments.run(tmp_path, tmp_path, with_vision=True, freeze=True)
    assert frozen == {"shoot": assignments.commitment(orders["shoot"])}


def test_assignment_control_orders_and_review_counts():
    ids = list("abcdefghij")
    orders = {
        "unguided": ids,
        "new": ids[::-1],
        **{k: ids[i:] + ids[:i] for i, k in enumerate(briefs.BRIEFS)},
    }
    summary = assignments.measure("new", ids, list("ej"), orders)
    assert summary == {
        "budget": 3,
        "choices": 2,
        "unguided": 0,
        "matched": 1,
        "unguided_to_90": 10,
        "matched_to_90": 6,
        "controls": [0, 0, 1, 1, 1, 0],
        "median": 0.5,
    }
    digest = assignments.commitment(orders)
    assert digest == assignments.commitment(dict(reversed(orders.items())))
    orders["new"] = ids[:-1]
    assert assignments.commitment(orders) != digest
    with pytest.raises(ValueError, match="entire collection"):
        assignments.measure("new", ids, list("ej"), orders)
    del orders["new"]
    with pytest.raises(ValueError, match="six controls"):
        assignments.measure("new", ids, list("ej"), orders)


def test_refuse_absent_or_tampered_shoot_before_ranking(tmp_path):
    with pytest.raises(FileNotFoundError):
        prepare.prepare(tmp_path, offline=True)
    with (
        patch("evals.shoots.__main__.rank_collections", side_effect=AssertionError),
        pytest.raises(ValueError),
    ):
        run(tmp_path, "local", "portfolio", False)
    bad = tmp_path / "altered.tsv"
    bad.write_text("invalid")
    with pytest.raises(ValueError):
        prepare.verified(bad, prepare.PRINTS)


@pytest.mark.parametrize("study", ["shoots", "landscapes", *SHEET_STUDIES])
def test_unguided_shoot_order_precedes_access_to_answers(study, tmp_path):
    for i in range(10):
        Image.new("RGB", (25, 25), (i, 3, 7)).save(tmp_path / f"{i}.png")
    images = {"example": discover_images(tmp_path)}
    ids = [r.image_id for r in images["example"]]
    with (
        patch("evals.shoots.__main__.inputs", return_value=images) as inputs,
        patch(
            "evals.shoots.__main__.answers", return_value={"example": ids[:2]}
        ) as answers,
        patch("evals.shoots.__main__.rank_collections") as rank,
    ):

        def rank_first(root, collections, method, criterion, grouped):
            answers.assert_not_called()
            assert dict(collections) == images
            return {"example": ids[1:]}

        rank.side_effect = rank_first
        frozen = run(tmp_path, "quick", "portfolio", False, study=study, freeze=True)
        assert frozen["example"] == commitment(
            {
                "backend": "quick",
                "criteria": "portfolio",
                "grouped": False,
                "order": ids[1:],
                "unscored": ids[:1],
            }
        )
        inputs.assert_called_once_with(tmp_path, study)
        answers.assert_not_called()
        inputs.reset_mock()
        summary = run(tmp_path, "quick", "portfolio", False, study=study)["example"]
        inputs.assert_called_once_with(tmp_path, study)
        answers.assert_called_once_with(tmp_path, study)
    assert summary["hits"] == summary["unscored"] == 1
    assert summary["min_review_for_90"] is None


def test_landscape_pdfs_cover_both_complete_studies():
    path = Path(landscapes.__file__).with_name("landscape-sources.json")
    sources = json.loads(prepare.verified(path, landscapes.SOURCES))
    assert set(sources) == set(landscapes.PROJECTS) == {"night", "walks"}
    for name, spec in sources.items():
        expected = 8 if name == "night" else 14
        assert len({p["sha256"] for p in spec["previews"]}) == expected
        assert sum(p["count"] for p in spec["pdfs"]) == landscapes.PROJECTS[name][1]
        for item in spec["pdfs"] + spec["previews"]:
            assert item["size"] > 0 and item["url"].startswith("https://")
        for pdf in spec["pdfs"]:
            positions = [n for group in pdf["transforms"].values() for n in group]
            assert len(positions) == len(set(positions))
            assert all(1 <= n <= pdf["count"] for n in positions)


def test_gallery_registration_requires_unique_whole_frame_matches(tmp_path):
    a = Image.linear_gradient("L").convert("RGB")
    b = a.transpose(Image.Transpose.ROTATE_90)
    a.save(tmp_path / "a.png")
    b.save(tmp_path / "b.png")
    assert landscapes.match(tmp_path, [b.resize((320, 220))]) == ["b"]
    for missing in ([], [b, b], [Image.new("RGB", (240, 240))]):
        with pytest.raises(ValueError):
            landscapes.match(tmp_path, missing)
    b.save(tmp_path / "also-b.png")
    with pytest.raises(ValueError, match="Ambiguous"):
        landscapes.match(tmp_path, [b])


def test_three_view_order_reuses_measurements_and_average_ranks(tmp_path):
    for i in range(3):
        Image.new("RGB", (1024, 512), (i, 1, 2)).save(tmp_path / f"{i}.png")
    cache = Cache(tmp_path / "eval.db")
    photos = discover_images(tmp_path)
    for i, photo in enumerate(photos):
        cache.store_inference(
            photo.image_id,
            apple.MODEL,
            apple.revision(),
            {"score": i / 2, "utility": False},
        )
        cache.store_inference(
            photo.image_id,
            curator.MODEL,
            curator.REVISION,
            {"score": 1.0 - i / 2, "embedding": "A" * 4096},
        )

    def preview(path):
        with Image.open(path) as image:
            assert image.size == (512, 256)
        return apple.VisionRating(score=0.25, utility=False)

    with patch.object(apple, "assess", side_effect=preview) as native:
        first = views.view_scores(cache, photos)
        assert first == views.view_scores(cache, photos[::-1])
        assert native.call_count == len(photos)
        assert list(first["three views"].values()) == [2.0] * 3
    with pytest.raises(ValueError, match="first"):
        views.view_scores(Cache(tmp_path / "empty.db"), photos)


def test_history_never_uses_target_picks_and_rejects_shared_inputs(tmp_path):
    np = pytest.importorskip("numpy", reason="Run with --extra curator.")
    cache = Cache(tmp_path / "eval.db")
    history = ["first", "second", "third"]
    target = {"right": 2.0, "left": 2.0}
    for name, direction in zip([*history, *target], [1, -1, -1, -1, 1], strict=True):
        vector = np.zeros(768, dtype="<f4")
        vector[0] = direction
        cache.store_inference(
            name,
            curator.MODEL,
            curator.REVISION,
            {"score": 0.5, "embedding": base64.b64encode(vector).decode()},
        )
    result = transfer.transfer(cache, history, ["first"], target)
    assert len(result) == 1000 and result[0] == ["left", "right"]
    assert transfer.transfer(cache, history, ["first"], target) == result
    assert any(order[0] == "right" for order in result)
    for earlier, picks in ((history, ["left"]), (history + ["right"], ["first"])):
        with pytest.raises(ValueError, match="separate"):
            transfer.transfer(cache, earlier, picks, target)
