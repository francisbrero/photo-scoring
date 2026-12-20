"""Keep the shuffled reviews separate from the two fixed keeper references."""

import json
from collections import Counter

import pytest

from evals.selection import cues, gaps, supplement
from evals.selection.repeatability import development_edits


def test_distinct_pages_and_reviewers():
    groups = cues.assignments()
    assert len(groups) == 3
    first = {}
    second = {}
    for group in groups:
        assert len({key for key, _, _ in group}) == len(group) == 50
        for key, repeat, order in group:
            assert sorted(order) == list(range(1, 101))
            table = second if repeat else first
            assert key not in table
            table[key] = order
    assert first.keys() == supplement.VALIDATION_FOLDS.keys() - {"ams"}
    assert len(second) == 9
    assert all(first[k] != order for k, order in second.items())


def test_each_cue_is_a_separate_flag():
    data = {"one": ["0537", "0267"], "two": ["7112"]}
    assert cues.agreement(data) == {
        "photos": 4,
        "identical": 2,
        "tables": {
            "moment": [[1, 0], [2, 1]],
            "setting": [[1, 1], [0, 2]],
            "form": [[1, 1], [1, 1]],
        },
    }


def test_combined_cues_and_shared_pick():
    data = {"trip": ["07" + "0" * 98, "1" * 100]}
    edits = {"trip": {"a": [2, 3], "b": [2, 4]}}
    order = {"trip": list(range(3, 101)) + [1, 2]}
    result = cues.compare(data, edits, order)
    shared = dict(photos=1, reviewed=0, picks=2, missed=2)
    assert result["combinations"][7] == shared
    assert result["combinations"][0] == dict(photos=99, reviewed=30, picks=2, missed=0)
    assert all(row == shared for row in result["by_cue"].values())


@pytest.mark.parametrize("bad", [[], ["2" * 99], ["8" * 100], [3], "0" * 100])
def test_bad_marks(tmp_path, bad):
    marks = cues.judgments()
    marks[next(k for k in marks if len(marks[k]) == 1)] = bad
    path = tmp_path / "cues.json"
    path.write_text(json.dumps(marks))
    with pytest.raises(ValueError, match="Invalid visual cues"):
        cues.judgments(path)


def test_second_judgment_required_only_for_the_sample(tmp_path):
    marks = cues.judgments()
    marks[next(k for k in marks if len(marks[k]) == 2)].pop()
    path = tmp_path / "cues.json"
    path.write_text(json.dumps(marks))
    with pytest.raises(ValueError, match="Invalid visual cues"):
        cues.judgments(path)
    marks["ams"] = ["0" * 100]
    path.write_text(json.dumps(marks))
    with pytest.raises(ValueError, match="141 eligible"):
        cues.judgments(path)


def test_fixed_sample_and_app_counts():
    marks = cues.judgments()
    assert sum(map(len, marks.values())) == 150
    agreement = cues.agreement(marks)
    assert agreement["photos"] == 900
    assert agreement["identical"] == 711
    assert agreement["tables"] == {
        "moment": [[719, 48], [31, 102]],
        "setting": [[229, 31], [43, 597]],
        "form": [[755, 20], [36, 89]],
    }
    edits = development_edits()
    rankings = json.loads(gaps.ORDERS.read_text())
    rows = cues.compare(marks, edits, rankings)["combinations"]
    assert [row["missed"] for row in rows] == [47, 30, 236, 48, 43, 1, 73, 9]
    assert sum((Counter(row) for row in rows), Counter()) == {
        "photos": 14100,
        "reviewed": 4230,
        "picks": 2820,
        "missed": 487,
    }
    with pytest.raises(ValueError, match="complete set"):
        cues.compare(marks, edits, {})
    rankings["x001"] = [1] * 100
    with pytest.raises(ValueError, match="distinct positions"):
        cues.compare(marks, edits, rankings)
