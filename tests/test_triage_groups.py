"""Local grouping uses content and preserves a separate ID for every frame."""

from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw, ImageEnhance, ImageOps
from pydantic import ValidationError

from photo_score.ingestion.discover import discover_images
from photo_score.triage import groups
from photo_score.triage.groups import (
    Fingerprint,
    fingerprint,
    fingerprint_image,
    group_fingerprints,
    group_photos,
)


def _scene() -> Image.Image:
    image = Image.new("RGB", (432, 288), "#3c6984")
    draw = ImageDraw.Draw(image)
    draw.ellipse((35, 35, 135, 135), fill="#e7d775")
    draw.polygon(((30, 260), (245, 40), (400, 260)), fill="#172a39")
    draw.rectangle((255, 153, 377, 185), fill="#aaa28a")
    return image


def test_distinct_content_order_progress_and_unreadable_inputs(tmp_path):
    scene = _scene()
    scene.save(tmp_path / "01.png")
    (tmp_path / "02.png").write_bytes((tmp_path / "01.png").read_bytes())
    (tmp_path / "03.png").write_bytes(b"bad")
    ImageOps.mirror(scene).save(tmp_path / "04.png")
    ImageEnhance.Brightness(scene).enhance(0.76).save(tmp_path / "05.jpg")
    (tmp_path / "06.jpg").write_bytes(b"other damage")
    photos = discover_images(tmp_path)
    first, duplicate, bad, other, darker, broken = [r.image_id for r in photos]
    assert first == duplicate

    calls = []
    with patch.object(groups, "fingerprint", wraps=fingerprint) as extract:
        result = group_photos(photos, progress=lambda i, n: calls.append((i, n)))
        assert extract.call_count == 5
    assert calls == [(i, 5) for i in range(5)]
    assert result == [[first, darker], [bad], [other], [broken]]


def test_public_samples_group_reframed_edits_without_merging_scenes():
    folder = Path(__file__).parents[1] / "packages/webapp/public/samples"
    names = [str(n) for n in range(1, 11)]
    frames = {}
    for name in names:
        with Image.open(folder / f"{name}.webp") as image:
            frames[name] = fingerprint_image(image)
            crop = image.crop((image.width * 0.02, image.height * 0.02, *image.size))
            crop.thumbnail((480, 480))
            darker = ImageEnhance.Brightness(crop).enhance(0.82)
            frames[name + "-edit"] = fingerprint_image(darker)
    assert group_fingerprints(frames) == [[name, name + "-edit"] for name in names]


def test_rotated_jpeg_uses_subsampling_and_cached_signatures(tmp_path):
    scene = _scene()
    exif = Image.Exif()
    exif[274] = 6
    exif[34665] = {36867: "2023:07:04 15:22:13"}
    path = tmp_path / "rotated.jpg"
    rotated = scene.transpose(Image.Transpose.ROTATE_90).resize((1152, 1728))
    rotated.save(path, exif=exif)
    with patch.object(
        groups, "prepare_preview", wraps=groups.prepare_preview
    ) as prepare:
        measured = fingerprint(path)
        assert prepare.call_args.args[0].width < rotated.width
    assert measured is not None and measured.second == 1688484133
    assert measured.aspect == 1.5
    cached = Fingerprint.model_validate_json(measured.model_dump_json())
    assert cached == measured
    original = fingerprint_image(scene)
    with patch.object(Image, "open", side_effect=AssertionError):
        assert group_fingerprints({"jpg": cached, "png": original}) == [["jpg", "png"]]


def test_time_relaxes_a_small_shift_but_cannot_join_different_scenes():
    time = datetime(2026, 12, 16, 10)
    scene = _scene()
    cropped = scene.crop((30, 20, *scene.size))
    first = fingerprint_image(scene, time)
    near = fingerprint_image(cropped, time + timedelta(seconds=2))
    late = fingerprint_image(cropped, time + timedelta(seconds=10))
    other = fingerprint_image(ImageOps.mirror(scene), time)
    assert group_fingerprints({"a": first, "b": other, "c": near}) == [
        ["a", "c"],
        ["b"],
    ]
    assert group_fingerprints({"a": first, "c": late}) == [["a"], ["c"]]
    assert group_fingerprints({"a": first, "c": fingerprint_image(cropped)}) == [
        ["a"],
        ["c"],
    ]


@pytest.mark.parametrize("number", [2, 4, 9])
def test_reframing_requires_a_matching_layout_and_nearby_camera_times(number):
    folder = Path(__file__).parents[1] / "packages/webapp/public/samples"
    time = datetime(2026, 12, 16, 10)
    with Image.open(folder / f"{number}.webp") as src:
        image = src.convert("RGB")
    crop = image.crop((image.width // 6, image.height // 6, *image.size))
    first = fingerprint_image(image, time)
    moved = fingerprint_image(crop, time + timedelta(seconds=15))
    assert first and moved and first.tiles and moved.tiles
    cached = Fingerprint.model_validate_json(moved.model_dump_json())
    assert group_fingerprints({"one": first, "two": cached}) == [["one", "two"]]
    assert group_fingerprints({"two": cached, "one": first}) == [["two", "one"]]

    untimed = fingerprint_image(crop)
    assert untimed and untimed.tiles is None
    for different in (
        untimed,
        fingerprint_image(crop, time + timedelta(seconds=16)),
        fingerprint_image(ImageOps.flip(image), time),
        moved.model_copy(update={"aspect": first.aspect * 2}),
    ):
        assert group_fingerprints({"a": first, "b": different}) == [["a"], ["b"]]


def test_corrupt_cached_color_counts_cannot_confirm_a_match():
    measured = fingerprint_image(_scene(), datetime(2026, 12, 16))
    assert measured and measured.tiles
    for counts in ({1: 1}, {-1: 384}, {0: -1}):
        with pytest.raises(ValidationError):
            Fingerprint.model_validate({**measured.model_dump(), "tiles": counts})


def test_low_information_or_different_aspect_stays_separate():
    gradient = Image.linear_gradient("L")
    flat = Image.new("RGB", (100, 100), "gray")
    assert fingerprint_image(flat) is None
    assert fingerprint_image(gradient) is None
    assert fingerprint_image(_scene().resize((4, 4))) is None
    frames = {
        "first": fingerprint_image(_scene()),
        "second": fingerprint_image(_scene().resize((300, 300))),
        "blank": fingerprint_image(flat),
        "gradient": fingerprint_image(gradient),
    }
    assert group_fingerprints(frames) == [[name] for name in frames]


def test_group_members_require_pairwise_agreement_even_when_first_matches_both():
    gray = _scene().convert("L").point(lambda v: v // 2 + 64)

    def tint(value):
        channel = Image.new("L", gray.size, value)
        image = Image.merge("YCbCr", (gray, channel, channel)).convert("RGB")
        return fingerprint_image(image)

    mid, cool, warm = tint(128), tint(120), tint(136)
    assert group_fingerprints({"m": mid, "w": warm}) == [["m", "w"]]
    assert group_fingerprints({"m": mid, "c": cool, "w": warm}) == [["m", "c"], ["w"]]


def test_cancel_before_or_during_grouping_discards_partial_output(tmp_path):
    assert group_photos([]) == []
    _scene().save(tmp_path / "1.png")
    _scene().save(tmp_path / "2.jpg")
    photos = discover_images(tmp_path)
    with patch.object(groups, "fingerprint", wraps=fingerprint) as extract:
        assert group_photos(photos, cancelled=lambda: True) == []
        extract.assert_not_called()
        assert group_photos(photos, cancelled=lambda: extract.call_count > 0) == []
        extract.assert_called_once()
    stop = iter([False, True])
    assert (
        group_fingerprints({"a": None, "b": None}, cancelled=lambda: next(stop)) == []
    )
