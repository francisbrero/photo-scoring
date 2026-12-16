"""Verify the frozen public index and synthetic inputs without downloading photos."""

import itertools
from collections import Counter
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image, ImageChops

from evals.bursts import prepare


def test_frozen_ranges_are_disjoint_and_complete() -> None:
    seen = set()
    intervals = []
    for split, expected, size in [
        ("dev", {3: 46, 4: 13, 5: 1}, 162_641_592),
        ("test", {3: 117, 4: 32, 5: 3}, 421_956_948),
    ]:
        rows = prepare.index(split)
        assert Counter(len(row["sizes"]) for row in rows) == expected
        assert sum(row["length"] for row in rows) == size
        for row in rows:
            assert set(row) == {"series", "part", "offset", "length", "sizes", "sha256"}
            assert 1 <= row["series"] <= 5953 and row["series"] not in seen
            seen.add(row["series"])
            assert len(bytes.fromhex(row["sha256"])) == 32
            assert 1 <= row["part"] <= 6 and min(row["sizes"]) > 0
            intervals.append(
                (row["part"], row["offset"], row["offset"] + row["length"])
            )
    intervals.sort()
    for (prev, _, end), (part, start, _) in itertools.pairwise(intervals):
        assert part != prev or start >= end


SYNTHETIC = b"1 1 2 0.1 3 1\n1 1 3 0.2 3 2\n1 2 3 0.9 1 2\n"


def test_labels_use_rank_one_and_ignore_other_training_groups() -> None:
    labels = prepare.parse_labels(SYNTHETIC + b"2 1 2 0.5 2 1\n", {1})
    assert labels == {1: {1: 3, 2: 1, 3: 2}}


@pytest.mark.parametrize(
    "data",
    [
        SYNTHETIC + SYNTHETIC,
        SYNTHETIC.replace(b"0.9", b"0.5"),
        SYNTHETIC.replace(b"0.9", b"0.4"),
        SYNTHETIC.replace(b"0.2 3", b"0.2 2"),
        SYNTHETIC.replace(b"1 2 3 0.9 1 2\n", b""),
        b"1 1 2 nan 1 2",
    ],
)
def test_invalid_pairs_cannot_change_a_winner(data: bytes) -> None:
    with pytest.raises(ValueError):
        prepare.parse_labels(data)


@pytest.mark.parametrize(
    "fmt,mode,extension", [("JPEG", "RGB", ".jpg"), ("PNG", "RGBA", ".png")]
)
def test_true_format_and_pixels_are_preserved(
    fmt: str, mode: str, extension: str
) -> None:
    source = BytesIO()
    Image.new(mode, (19, 13), "#305080").save(source, format=fmt)
    suffix, data = prepare.clean(source.getvalue())
    assert suffix == extension
    with Image.open(source) as before, Image.open(BytesIO(data)) as after:
        assert not after.getexif() and not after.info
        assert not any(
            b.getbbox() for b in ImageChops.difference(before, after).split()
        )


def test_unexpected_orientation_and_transparency_fail_closed() -> None:
    exif = Image.Exif()
    exif[274] = 6
    source = BytesIO()
    Image.new("RGB", (18, 12)).save(source, format="JPEG", exif=exif)
    with pytest.raises(ValueError, match="orientation"):
        prepare.clean(source.getvalue())
    source = BytesIO()
    Image.new("RGBA", (18, 12)).save(source, format="PNG")
    with pytest.raises(ValueError, match="transparency"):
        prepare.clean(source.getvalue())


def test_verified_range_is_cacheable_and_offline_replay_is_strict(
    tmp_path: Path,
) -> None:
    calls = []

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request.headers["Range"])
        return httpx.Response(
            206,
            headers={"Content-Range": "bytes 5-7/20"},
            stream=httpx.ByteStream(b"abc"),
        )

    path = tmp_path / "slice.bin"
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        args = (client, path, "https://example.test/part", prepare.digest(b"abc"), 3, 5)
        with pytest.raises(FileNotFoundError):
            prepare.fetch(*args, offline=True)
        assert prepare.fetch(*args, offline=False) == b"abc"
        assert prepare.fetch(*args, offline=True) == b"abc"
        path.write_bytes(b"bad")
        with pytest.raises(ValueError, match="hash mismatch"):
            prepare.fetch(*args, offline=True)
    assert calls == ["bytes=5-7"]


def test_no_fallback_to_full_archive(tmp_path: Path) -> None:
    transport = httpx.MockTransport(
        lambda _: httpx.Response(200, content=b"whole archive")
    )
    path = tmp_path / "slice.bin"
    with (
        httpx.Client(transport=transport) as client,
        pytest.raises(ValueError, match="pinned byte range"),
    ):
        prepare.fetch(
            client, path, "https://example.test/part", "x", 3, 5, offline=False
        )
    assert not path.exists()
