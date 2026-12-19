"""Pair counts and reference separation for the camera-time stress test."""

from unittest.mock import patch

import pytest

from evals.bursts import grouping


def test_each_pair_in_a_stack_counts_and_mixed_stacks_are_reported():
    scenes = [
        {"scene": "one", "candidates": [{"id": key} for key in "abc"]},
        {"scene": "two", "candidates": [{"id": key} for key in "de"]},
    ]
    assert grouping.counts([list("abd"), list("ce")], scenes) == {
        "photos": 5,
        "series": 2,
        "possible_pairs": 4,
        "same_series": 1,
        "different_series": 3,
        "mixed_stacks": 2,
    }
    for cards in ("abc", "abcdeee", "abcdf"):
        with pytest.raises(ValueError):
            grouping.counts([list(cards)], scenes)


def test_freeze_requires_no_answer_key_and_commits_to_the_group_members(tmp_path):
    with patch.object(grouping, "predict") as prediction:
        prediction.return_value = {"reframes": [["a", "b"], ["c"]]}
        result = grouping.run(tmp_path, "test", freeze=True)
        assert list(result) == ["digest"]
        prediction.return_value = {"reframes": [["a"], ["b", "c"]]}
        assert result != grouping.run(tmp_path, "test", freeze=True)
