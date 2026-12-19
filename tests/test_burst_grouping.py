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


def test_freeze_also_commits_to_every_display_position_without_a_key(tmp_path):
    with (
        patch.object(grouping, "predict", return_value={}),
        patch.object(grouping, "ranking_orders") as ranks,
    ):
        ranks.return_value = {"Library": {"ungrouped": ["a", "b", "c"]}}
        first = grouping.run(tmp_path, "test", freeze=True, selection=True)
        ranks.return_value["Library"]["ungrouped"] = ["a", "c", "b"]
        second = grouping.run(tmp_path, "test", freeze=True, selection=True)
    assert first["digest"] == second["digest"]
    assert first["orders_digest"] != second["orders_digest"]


def test_wider_scene_coverage_can_lose_exact_winners_at_both_budgets():
    scenes = [
        {
            "scene": str(i),
            "candidates": [
                {"id": f"{i}a", "rank": 1},
                {"id": f"{i}b", "rank": 2},
            ],
        }
        for i in range(20)
    ]
    stacks = [[f"{i}b", f"{i}a"] for i in range(20)]
    original = [key for stack in stacks for key in stack]
    alternatives, _ = grouping.prioritize_groups(original, stacks)
    baseline = grouping.selection_counts(original, scenes)
    changed = grouping.selection_counts(alternatives, scenes)
    assert baseline == {
        "reviews_5": 2,
        "hits_5": 1,
        "series_5": 1,
        "reviews_30": 12,
        "hits_30": 6,
        "series_30": 6,
        "to_90": 36,
    }
    assert changed["series_5"] == 2
    assert changed["series_30"] == 12
    assert changed["hits_30"] == changed["hits_5"] == 0
    assert changed["to_90"] == 38
    with pytest.raises(ValueError):
        grouping.selection_counts(original[:-1], scenes)
