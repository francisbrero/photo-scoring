"""Synthetic rankings only. No network, model or public photographs required."""

import pytest

from evals.bursts.__main__ import measure
from evals.selection.ranking import rank_opaque


def scene(name: str, keys: str) -> dict:
    # Deliberately invert file order to catch source-order assumptions.
    return {
        "scene": name,
        "candidates": [
            {"id": k, "rank": i} for i, k in reversed(list(enumerate(keys, 1)))
        ],
    }


def test_one_budget_and_independent_series_diagnostics():
    scenes = [scene("short", "abc"), scene("long", "defgh")]
    result = measure(scenes, list("aedbcfgh"), [])
    assert result["budget"] == 2
    assert result["hits"] == 1
    assert result["marked"] == result["scenes_reviewed"] == 2
    assert result["to_90"] == 3
    assert result["single_choice_hits"] == 1
    assert result["weighted_best"] == 3 / 8
    assert result["pairs"] == 13
    assert result["correctly_ordered_pairs"] == 12
    assert result["random_first_expected"] == pytest.approx(1 / 3 + 1 / 5)


def test_missing_series_counts_as_a_miss():
    result = measure(
        [scene("one", "abc"), scene("two", "def")], list("abc"), list("def")
    )
    assert result["unscored"] == 3
    assert result["reviewed"] == 1
    assert result["recall"] == result["weighted_best"] == 0.5
    assert result["single_choice_scenes"] == 2
    assert result["pairs"] == 6 and result["correctly_ordered_pairs"] == 3
    assert result["to_90"] is None


@pytest.mark.parametrize("bad", [2, True, 0, "1"])
def test_malformed_reference_fails(bad):
    s = scene("one", "abc")
    s["candidates"][-1]["rank"] = bad
    with pytest.raises(ValueError):
        measure([s], list("abc"), [])


def test_ambiguous_series_or_partial_order_fail():
    one = scene("one", "abc")
    for scenes in [[one, scene("one", "def")], [one, scene("two", "cdef")]]:
        with pytest.raises(ValueError):
            measure(scenes, list("abcdef"), [])
    with pytest.raises(ValueError):
        measure([one], ["a"], [])


def test_frozen_inputs_checked_before_scoring(tmp_path):
    (tmp_path / "opaque").mkdir()
    (tmp_path / "opaque" / "a.jpg").write_bytes(b"edited")
    with pytest.raises(ValueError, match="exact"):
        rank_opaque(tmp_path, "wrong", 1, "local", "portfolio", False)
