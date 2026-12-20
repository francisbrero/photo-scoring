"""Check the pairing protocol without reading pictures or installing models."""

import json
from collections import Counter

import pytest

from evals.selection import repetitions


def test_frozen_labels_cover_the_training_trips_and_no_others():
    rows = repetitions.labels()
    assert len(rows) == 429
    result = repetitions.agreement(rows)
    assert result["repeated"] == 858
    assert result["repeat_table"] == [[248, 42, 0], [33, 464, 15], [0, 10, 46]]
    assert result["same_label"] == 758
    assert result["agree_repeated"] + result["agree_distinct"] == 783
    assert [sum(v) for v in result["first_by_band"].values()] == [858] * 5


def test_each_repeat_is_assigned_to_a_different_editor():
    pairs = Counter()
    groups = repetitions.assignments()
    assert len(groups) == 3
    for group in groups:
        assert len({(k, j) for k, j, _ in group}) == len(group) == 1716
        pairs.update(group)
    assert len(pairs) == 5148
    for key in repetitions.trips():
        assert key != "ams" and not key.startswith("z")
        assert all(pairs[key, j, 0] == 1 for j in range(10))
        assert sum(pairs[key, j, 1] for j in range(10)) == 2


def test_hash_order_breaks_similarity_ties():
    np = pytest.importorskip("numpy")
    matrix = np.identity(100)
    expected = [(i, j) for i in range(1, 101) for j in range(i + 1, 101)]
    actual = repetitions.indices("example", matrix, matrix)
    for i, j, rank in actual:
        assert (i, j) == expected[rank - 1]
    with pytest.raises(ValueError, match="100 photographs"):
        repetitions.indices("example", matrix[:-1], matrix)


def test_sampling_bands_and_record_validation():
    key = "example"
    picks = repetitions.sample(key)
    assert len(picks) == len(set(picks)) == 10
    for j, (a, b) in enumerate(zip(repetitions.BANDS, repetitions.BANDS[1:])):
        assert all(a < pos <= b for pos in picks[2 * j : 2 * j + 2])
    data = [[1, j + 2, pos, 0] for j, pos in enumerate(picks)]
    data[0].append(2)
    data[3].append(1)
    repetitions.validate(key, data, {0, 3})
    for invalid in (
        [1, 1, picks[0], 0, 1],
        [2, 1, picks[0], 0, 1],
        [1, 101, picks[0], 0, 1],
        [1, 2, picks[1], 0, 1],
        [1, 2, picks[0], 0],
        [1, 2, picks[0], 3, 0],
        [1, 2, picks[0], 0, False],
        [1, 3, picks[0], 0, 1],
    ):
        with pytest.raises(ValueError):
            repetitions.validate(key, [invalid, *data[1:]], {0, 3})


def test_repeated_judgments_do_not_double_count_the_first_vote():
    rows = [[1, 2, 6, 1, 1], [1, 3, 10, 0, 2], [4, 5, 120, 2, 1], [6, 7, 300, 2]]
    result = repetitions.agreement({"test": rows})
    assert result["repeated"] == 3 and result["same_label"] == 1
    assert result["agree_distinct"] == 0 and result["agree_repeated"] == 2
    assert result["first_by_band"]["10"] == [1, 1, 0]
    assert sum(map(sum, result["first_by_band"].values())) == 4


def test_refuse_wrong_album_set(tmp_path):
    file = tmp_path / "pairs.json"
    file.write_text(json.dumps({"ams": []}))
    with pytest.raises(ValueError, match="429 permitted"):
        repetitions.labels(file)
