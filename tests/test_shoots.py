"""Verify the frozen public source list without retrieving any photographer data."""

import csv
import json
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image, ImageChops

from evals.shoots import prepare
from evals.shoots.__main__ import run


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
