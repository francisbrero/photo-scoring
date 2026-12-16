"""Verify the REAL-CUR protocol on synthetic photos without network or weights."""

import hashlib
import json
from io import BytesIO
from zipfile import ZipFile

import pytest
from PIL import Image

from evals.selection import __main__ as benchmark
from evals.selection import dataset


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def sample(tmp_path, monkeypatch):
    """Ten labelled inputs, two conflicting copies and some archive noise."""
    monkeypatch.setattr(dataset, "SPLITS", {"dev": (1,)})
    monkeypatch.setattr(dataset, "SPLIT_OF", {"album_01": "dev"})
    labels = {}
    paths = []
    with ZipFile(tmp_path / "realcur.zip", "w") as archive:
        for i in range(10):
            buffer = BytesIO()
            Image.new("RGB", (50, 40), (i, 30, 80)).save(buffer, "PNG")
            data = buffer.getvalue()
            digest = _digest(data)
            rating = i % 5 + 1
            labels[digest] = rating
            paths.append(f"dev/album_01/{digest}.png")
            archive.writestr(f"Album_1/{rating}/private name {i}.PNG", data)
        archive.writestr("Album_1/1/a.jpg", b"conflicting")
        archive.writestr("Album_1/5/b.jpg", b"conflicting")
        archive.writestr("__MACOSX/Album_1/5/._a.jpg", b"metadata")
        archive.writestr("Album_1/5/../../unexpected.jpg", b"unexpected")

    data = (tmp_path / "realcur.zip").read_bytes()
    names = ("\n".join(sorted(paths)) + "\n").encode()
    scores = (
        json.dumps({"album_01": labels}, indent=2, sort_keys=True) + "\n"
    ).encode()
    monkeypatch.setattr(dataset, "ARCHIVE_SHA", _digest(data))
    monkeypatch.setattr(dataset, "INPUTS_SHA", _digest(names))
    monkeypatch.setattr(dataset, "RATINGS_SHA", _digest(scores))
    dataset.prepare(tmp_path)
    return tmp_path, labels


def test_disjoint_albums():
    dev = set(dataset.albums("dev"))
    holdout = set(dataset.albums("holdout"))
    assert not dev & holdout
    assert dev | holdout == {f"album_{i:02d}" for i in range(1, 15)}
    assert {"album_03", "album_06"} <= dev
    assert {"album_02", "album_11"} <= holdout


def test_verified_extraction_reusable_and_ranking_blind(sample):
    root, labels = sample
    dataset.prepare(root)
    assert dataset.references(root, "album_01") == labels
    assert not (root / "unexpected.jpg").exists()
    (root / "ratings.json").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="Owner ratings"):
        dataset.references(root, "album_01")
    # Scoring uses only the independently verified input list.
    photos = dataset.records(root, "album_01")
    assert [r.filename for r in photos] == [f"{i}.png" for i in sorted(labels)]
    assert all(r.filename == r.relative_path for r in photos)
    rankings = benchmark.rank(root, "dev", "quick", "portfolio")
    assert set(rankings["album_01"]) == set(labels)
    with pytest.raises(ValueError, match="offline"):
        benchmark.rank(root, "dev", "cloud", "portfolio")


def test_altered_archive_rejected_before_unpack(tmp_path, monkeypatch):
    monkeypatch.setattr(dataset, "urlopen", lambda *a, **kw: BytesIO(b"html"))
    with pytest.raises(ValueError, match="realcur.zip"):
        dataset.prepare(tmp_path)
    assert not list(tmp_path.iterdir())
    (tmp_path / "realcur.zip").write_bytes(b"wrong zip")
    with pytest.raises(ValueError, match="realcur.zip"):
        dataset.prepare(tmp_path)


@pytest.mark.parametrize("change", ["altered", "extra", "removed", "renamed"])
def test_input_drift_detected(sample, change):
    root, _ = sample
    first = dataset.records(root, "album_01")[0].file_path
    if change == "altered":
        first.write_bytes(b"replacement")
        with pytest.raises(ValueError, match="different content"):
            dataset.prepare(root)
        assert first.read_bytes() == b"replacement"
    elif change == "extra":
        (first.parent / "extra.jpg").write_bytes(first.read_bytes())
    elif change == "removed":
        first.unlink()
    else:
        first.rename(first.parent / "rename.png")
    with pytest.raises(ValueError, match="images in album_01"):
        dataset.records(root, "album_01")


def test_owner_threshold_budget_and_replay(sample):
    root, labels = sample
    ordered = sorted(labels, key=labels.get, reverse=True)
    rankings = {"album_01": ordered}
    path = root / "scores" / "method.json"
    benchmark.save_rankings(path, rankings)
    saved = json.loads(path.read_text())
    assert saved == rankings
    table = benchmark.report(root, "dev", saved)
    assert "3/10 | 2/2 | 0 | 100.0% | 66.7% | 2 | 0" in table
    assert "1/1 albums met" in table
    assert "recover 0.6 on average" in table
    # Failed reviews count as misses, including the first 5/5 photo.
    partial = benchmark.report(root, "dev", {"album_01": ordered[1:]})
    assert "3/10 | 1/2 | 1 | 50.0% | 33.3% | — | 1" in partial
    with pytest.raises(FileExistsError):
        benchmark.save_rankings(path, rankings)
    with pytest.raises(ValueError, match="exactly"):
        benchmark.report(root, "dev", {})
    with pytest.raises(ValueError, match="duplicate"):
        benchmark.report(root, "dev", {"album_01": ordered * 2})
    with pytest.raises(ValueError, match="belong"):
        benchmark.report(root, "dev", {"album_01": [*ordered, "unknown"]})
