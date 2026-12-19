"""Exercise the travel split without Flickr, human labels or any app cache."""

import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from evals.selection import albums
from photo_score.triage.reference import collection_digest


@pytest.fixture
def archive(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    photos = {f"1/{i}_123456abcd_b.jpg": str(i).encode() for i in range(100)}
    data = BytesIO()
    with ZipFile(data, "w") as z:
        # The archive has no selection files or photos from any other city.
        rows = [{"url": "http://farm1.static.flickr.com/" + key} for key in photos]
        z.writestr("Example.json", json.dumps(rows))
    digest = collection_digest(hashlib.sha256(v).hexdigest() for v in photos.values())
    monkeypatch.setattr(albums, "BLIND", {"Example": ("01-Example", digest)})
    monkeypatch.setattr(
        albums, "INDEX_SHA", hashlib.sha256(data.getvalue()).hexdigest()
    )
    files = {"https://live.staticflickr.com/" + k: v for k, v in photos.items()}
    files[albums.INDEX] = data.getvalue()

    def fetch(url: str, *, timeout: int) -> BytesIO:
        if url not in files:
            raise OSError("Download interrupted")
        return BytesIO(files[url])

    monkeypatch.setattr(albums, "urlopen", fetch)
    return files


def test_blind_install_is_repeatable_and_offline(tmp_path: Path, archive: dict) -> None:
    albums.prepare(tmp_path)
    folder = tmp_path / "01-Example"
    files = sorted(folder.iterdir())
    assert [f.name for f in files] == [f"{i:03}.jpg" for i in range(1, 101)]
    assert [f.read_bytes() for f in files] == sorted(
        (str(i).encode() for i in range(100)), key=lambda b: hashlib.sha256(b).digest()
    )
    archive.clear()
    albums.prepare(tmp_path)
    albums.prepare(tmp_path, verify_only=True)
    files[0].write_bytes(b"edited")
    with pytest.raises(ValueError, match="altered photos"):
        albums.prepare(tmp_path)
    assert files[0].read_bytes() == b"edited"


@pytest.mark.parametrize("failure", ["index", "missing", "changed"])
def test_failed_download_leaves_no_partial_album(
    tmp_path: Path, archive: dict, failure: str
) -> None:
    key = next(iter(archive))
    if failure == "index":
        archive[albums.INDEX] = b"changed index"
    elif failure == "missing":
        del archive[key]
    else:
        archive[key] = b"unexpected replacement"
    with pytest.raises((OSError, ValueError)):
        albums.prepare(tmp_path)
    assert not list(tmp_path.iterdir())


def test_verify_only_never_downloads_or_follows_an_alias(
    tmp_path: Path, archive: dict
) -> None:
    archive.clear()
    with pytest.raises(ValueError, match="local album"):
        albums.prepare(tmp_path, verify_only=True)
    assert not list(tmp_path.iterdir())
    (tmp_path / "01-Example").symlink_to(
        tmp_path / "elsewhere", target_is_directory=True
    )
    with pytest.raises(ValueError, match="local album"):
        albums.prepare(tmp_path)
    assert not (tmp_path / "elsewhere").exists()
