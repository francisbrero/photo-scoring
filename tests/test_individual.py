"""Audit assignments and counts without accessing photos or model weights."""

import json
from collections import Counter

import pytest

from evals.selection import individual, repetitions


def test_frozen_grades_and_repeat_agreement():
    data = individual.ratings()
    result = individual.agreement(data)
    assert len(data) == 429
    assert result["grades"] == [520, 3919, 2741, 519, 23]
    assert result["repeated"] == 858
    assert result["same"] == 677
    assert result["within_one"] == 857
    assert sum(map(sum, result["repeat_table"])) == 858


def test_repeated_ratings_are_assigned_to_another_editor():
    counts = Counter()
    groups = individual.assignments()
    assert len(groups) == 3
    for group in groups:
        assert len({(k, f) for k, f, _ in group}) == len(group) == 52 * 55
        counts.update(group)
    for key in repetitions.trips():
        assert key != "ams" and not key.startswith("z")
        frames = individual.sample(key)
        assert len(set(frames)) == 18
        for j, frame in enumerate(frames):
            assert counts[key, frame, 0] == 1
            assert counts[key, frame, 1] == (j < 2)


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows.pop(),
        lambda rows: rows[0].pop(),
        lambda rows: rows[-1].append(2),
        lambda rows: rows[1].__setitem__(0, rows[2][0]),
        lambda rows: rows[1].__setitem__(1, False),
        lambda rows: rows[0].__setitem__(2, -1),
        lambda rows: rows[2].__setitem__(1, 5),
    ],
)
def test_malformed_grade_file_rejected(tmp_path, change):
    data = json.loads(individual.RATINGS.read_text())
    key = next(iter(data))
    change(data[key])
    file = tmp_path / "ratings.json"
    file.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=key):
        individual.ratings(file)


def test_different_album_set_rejected(tmp_path):
    file = tmp_path / "ratings.json"
    file.write_text(json.dumps({"ams": []}))
    with pytest.raises(ValueError, match="429 permitted"):
        individual.ratings(file)


def test_grade_counts_only_the_first_rating_and_both_reference_edits(monkeypatch):
    rows = {"one": [[1, 4, 1], [3, 3], [40, 4]]}
    summary = individual.agreement(rows)
    assert summary["grades"] == [0, 0, 0, 1, 2]
    assert summary["repeated"] == 1
    assert summary["within_one"] == 0
    monkeypatch.setattr(individual.supplement, "VALIDATION_FOLDS", {"one": 1})
    monkeypatch.setattr(
        individual.mosaic,
        "references",
        lambda: {"one": {"primary": [1, 3, 40], "repeat": [1, 40]}},
    )
    counts = individual.compare(rows, {"one": list(range(1, 101))})
    assert counts[4] == dict(photos=2, picks=4, found=2, reviewed=1)
    assert counts[3] == dict(photos=1, picks=1, found=1, reviewed=1)
    assert counts[1]["photos"] == 0
    with pytest.raises(ValueError):
        individual.compare(rows, {"one": [1] * 100})
    with pytest.raises(ValueError):
        individual.compare(rows, {"other": list(range(1, 101))})
