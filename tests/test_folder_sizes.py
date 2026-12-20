"""Verify the small folders and extensions without downloading any photos."""

from collections import Counter
import hashlib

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
