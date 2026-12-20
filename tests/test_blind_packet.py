"""Private, independent edits work as keeper folders in both clients."""

import json
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image

from evals.selection import blind
from photo_score.ingestion.discover import discover_images
from photo_score.storage.models import PhotoChangedError
from photo_score.triage.reference import folder_keepers


def _album(tmp_path: Path, size: int = 16) -> Path:
    source = tmp_path / "source"
    source.mkdir()
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = "hidden-caption"
    for i in range(size):
        Image.new("RGB", (90, 45), (i, 50, 180)).save(
            source / f"private-name-{i}.png", exif=exif
        )
    return source


def test_private_blind_edit_across_rename_and_duplicates(tmp_path):
    source = _album(tmp_path)
    packet = tmp_path / "trial"
    shutil.copyfile(source / "private-name-0.png", source / "extra.png")
    code = blind.prepare(source, packet)
    sheets = packet / "sheets"
    assert {p.name for p in sheets.iterdir()} == {"BRIEF.md", "00001.jpg"}
    brief = (sheets / "BRIEF.md").read_text()
    assert "16 photos" in brief and "exactly 2" in brief and code in brief
    for p in (packet / "manifest.json", *sheets.iterdir()):
        assert b"private-name" not in p.read_bytes()
        assert b"hidden-caption" not in p.read_bytes()
    with Image.open(sheets / "00001.jpg") as sheet:
        assert not sheet.getexif()
        # The first upright frame is taller than it is wide.
        assert sheet.getpixel((130, 73))[2] > 140
        assert sheet.getpixel((99, 108))[2] < 60

    (source / "private-name-1.png").rename(source / "other.png")
    (source / "extra.png").unlink()
    photos = discover_images(source, strict=True)
    by_hash = sorted(p.image_id for p in photos)
    keepers = blind.seal(source, packet, code, [16, 5])
    assert folder_keepers(photos, keepers) == [by_hash[15], by_hash[4]]
    assert json.loads((packet / "edit" / "edit.json").read_text()) == {
        "code": code,
        "numbers": [16, 5],
        "strongest": [16],
    }
    assert all(not f.is_symlink() and f.stat().st_nlink == 1 for f in keepers.iterdir())
    with pytest.raises(ValueError, match="never replaced"):
        blind.prepare(source, packet)
    with pytest.raises(ValueError, match="never replaced"):
        blind.seal(source, packet, code, [5, 6])
    assert folder_keepers(photos, keepers) == [by_hash[15], by_hash[4]]


def test_shuffled_second_edit_and_even_sheets(tmp_path):
    source = _album(tmp_path, 51)
    packet = tmp_path / "trial"
    primary = blind.prepare(source, tmp_path / "first")
    code = blind.prepare(source, packet, shuffle=True)
    assert code != primary
    assert code == blind.prepare(source, tmp_path / "repeat", shuffle=True)
    sheets = packet / "sheets"
    assert {p.name for p in sheets.iterdir()} == {"00001.jpg", "00027.jpg", "BRIEF.md"}
    with Image.open(sheets / "00001.jpg") as a, Image.open(sheets / "00027.jpg") as b:
        assert a.size == b.size
    picks = [1, 26, 27, 44, 51]
    with pytest.raises(ValueError, match="do not match"):
        blind.seal(source, packet, primary, picks)
    folder = blind.seal(source, packet, code, picks)
    photos = blind._album(source, packet, True)
    assert folder_keepers(photos, folder) == [photos[i - 1].image_id for i in picks]


@pytest.mark.parametrize(
    "numbers", [[1], [1, 1], [0, 2], [-1, 1], [1, 17], [True, 2], [1, 2, 3]]
)
def test_require_exact_edit(tmp_path, numbers):
    source = _album(tmp_path)
    packet = tmp_path / "trial"
    code = blind.prepare(source, packet)
    with pytest.raises(ValueError, match="2 distinct"):
        blind.seal(source, packet, code, numbers)
    assert not (packet / "edit").exists()


@pytest.mark.parametrize(
    "mutation", ["image", "sheet", "brief", "extra", "manifest", "link"]
)
def test_stale_or_altered_packet(tmp_path, mutation):
    source = _album(tmp_path)
    packet = tmp_path / "trial"
    code = blind.prepare(source, packet)
    sheets = packet / "sheets"
    if mutation == "image":
        Image.new("RGB", (20, 10)).save(source / "private-name-5.png")
    elif mutation == "link":
        page = sheets / "00001.jpg"
        page.rename(tmp_path / "copy.jpg")
        page.symlink_to(tmp_path / "copy.jpg")
    else:
        file = {
            "sheet": sheets / "00001.jpg",
            "brief": sheets / "BRIEF.md",
            "extra": sheets / "answers.jpg",
            "manifest": packet / "manifest.json",
        }[mutation]
        file.write_text("changed")
    with pytest.raises(ValueError):
        blind.seal(source, packet, code, [4, 7])
    assert not (packet / "edit").exists()


def test_never_mix_answers_or_leave_partial_edit(tmp_path, monkeypatch):
    source = _album(tmp_path)
    with pytest.raises(ValueError, match="separate"):
        blind.prepare(source, source / "test")
    packet = tmp_path / "trial"
    code = blind.prepare(source, packet)
    read = blind._bytes
    calls = 0

    def detect_change(photo):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PhotoChangedError("changed")
        return read(photo)

    monkeypatch.setattr(blind, "_bytes", detect_change)
    with pytest.raises(PhotoChangedError):
        blind.seal(source, packet, code, [1, 2])
    assert {p.name for p in packet.iterdir()} == {"sheets", "manifest.json"}


def test_sizes_and_strict_budget(tmp_path):
    assert "Pick the strongest photograph." in blind._brief(4, "trial")
    assert blind._pages(100) == {"00001.jpg": 0, "00051.jpg": 50}
    assert list(blind._pages(168).values()) == [0, 42, 84, 126]
    assert blind._pick_count(100) == 10 and blind._pick_count(168) == 17
    with pytest.raises(ValueError, match="four"):
        blind.prepare(_album(tmp_path, 3), tmp_path / "trial")


def test_pasted_reply(tmp_path, monkeypatch):
    source = _album(tmp_path)
    packet = tmp_path / "trial"
    code = blind.prepare(source, packet)
    args = ["blind", "seal", str(source), str(packet)]
    monkeypatch.setattr(sys, "argv", [*args, f"{code} 4 and 11"])
    with pytest.raises(SystemExit) as exc:
        blind.main()
    assert exc.value.code == 2 and not (packet / "edit").exists()
    monkeypatch.setattr(sys, "argv", [*args, f" {code}\n4 11\n"])
    blind.main()
    assert json.loads((packet / "edit" / "edit.json").read_text())["numbers"] == [4, 11]
