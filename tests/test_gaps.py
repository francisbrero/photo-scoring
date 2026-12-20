"""Verify scene judgments against the ranking actually evaluated."""

import json
from collections import Counter

import pytest

from evals.selection import gaps, individual, reliability, supplement


def test_frozen_rankings_reproduce_both_original_edits():
    orders = json.loads(gaps.ORDERS.read_text())
    assert orders.keys() == supplement.VALIDATION_FOLDS.keys()
    subset = json.loads(reliability.ORDERS.read_text())
    assert all(orders[k] == v for k, v in subset.items())
    edits = gaps.development_edits()
    result = reliability.totals(
        (picks, orders[key]) for key, pair in edits.items() for picks in pair.values()
    )
    assert result == dict(
        edits=284, best_five=627, shared_ten=1387, hits=2351, passed=136
    )
    counts = individual.compare(individual.ratings(), orders)
    assert [v["picks"] - v["found"] for v in counts] == [0, 28, 40, 8, 1]


def test_assignment_keeps_all_candidates_and_shuffles_repeats():
    orders = json.loads(gaps.ORDERS.read_text())
    absent = gaps.missed(orders, gaps.development_edits())
    assert len(absent) == 138
    assert sum(map(len, absent.values())) == 416
    groups = gaps.assignments(orders, absent)
    counts = Counter()
    seen = {}
    for group in groups:
        assert len({key for key, *_ in group}) == len(group) == 52
        for key, repeat, choices, questions in group:
            assert sorted(choices) == sorted(orders[key][:30])
            assert sorted(questions) == absent[key]
            assert set(choices).isdisjoint(questions)
            if key in seen:
                assert seen[key] != choices
            seen[key] = choices
            counts[repeat] += 1
    assert counts == {0: 138, 1: 18}


def test_frozen_judgments_account_for_every_exact_miss():
    result = gaps.run()
    assert result["distinct_misses"] == [289, 96, 31]
    assert result["missed_selections"] == [346, 108, 35]
    assert sum(result["missed_selections"]) == 2840 - 2351
    assert result["missed_strongest"] == [96, 41, 14]
    assert result["repeat_table"] == [[45, 1, 0], [1, 5, 2], [0, 1, 4]]
    assert result["same_grade"] == 54
    assert result["agree_on_presence"] == 57
    assert result["edits_missing_multiple_stories"] == 91
    assert result["needed_beyond_substitutions"] == 136


def test_gallery_refuses_overwrite_before_reading_any_photos(tmp_path):
    dest = tmp_path / "review.html"
    dest.write_text("existing work")
    with pytest.raises(FileExistsError):
        gaps.gallery(dest, {}, {}, {})
    assert dest.read_text() == "existing work"
    with pytest.raises(ValueError):
        gaps.gallery(tmp_path / "text.txt", {}, {}, {})


def test_miss_in_both_lists_counts_twice_even_for_a_substitute():
    edits = {"a": {"primary": [34, 38], "repeat": [34]}}
    result = gaps.report({"a": [[34, 2, 1, 1, 3], [38, 0, 0, 0, 0]]}, edits)
    assert result["distinct_misses"] == [1, 0, 1]
    assert result["missed_selections"] == [1, 0, 2]
    assert result["same_grade"] == 1
    assert result["agree_on_presence"] == 2


@pytest.mark.parametrize(
    "bad",
    [
        [34, 0, 1, 0, 0],
        [34, 1, 31, 0, 0],
        [34, 2, 0, 0, 0],
        [35, 2, 15, 0, 0],
        [34, 2, 15],
        [34, 2, 15, 3, 10],
        [34, True, 15, 0, 0],
    ],
)
def test_invalid_binding_rejected(bad):
    with pytest.raises(ValueError):
        gaps.validate({"a": [bad]}, {"a": list(range(1, 101))}, {"a": [34]})
