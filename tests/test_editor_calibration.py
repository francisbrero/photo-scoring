"""Forecasts for the number of matches with an independent ten-photo edit."""

import pytest

from evals.selection.calibration import evaluate, replay


def test_error_compares_with_individual_edits_and_groups_break_ties_by_trip():
    forecasts = dict.fromkeys("dcab", 8)
    hits = {"a": (8, 8), "b": (9, 7), "c": (7, 9), "d": (9, 9)}
    row = evaluate(forecasts, hits)
    assert row["absolute_error"] == 0.75
    assert row["correlation"] is None
    assert [group["trips"] for group in row["groups"]] == [2, 1, 1]
    assert [group["passes"] for group in row["groups"]] == [[1, 0], [0, 1], [1, 1]]


@pytest.mark.parametrize("value", [-1, 11, float("nan"), True, "4"])
def test_forecast_range(value):
    with pytest.raises(ValueError, match="between"):
        evaluate({"a": value, "b": 0, "c": 1}, dict.fromkeys("abc", (7, 8)))


@pytest.mark.parametrize("pair", [(4, 5, 6), (0, 11), (True, 7), (8, 7.5)])
def test_needs_two_valid_edits_per_trip(pair):
    with pytest.raises(ValueError, match="integer"):
        evaluate(dict.fromkeys("abc", 9.0), dict.fromkeys("abc", pair))


def test_matched_trips_only():
    with pytest.raises(ValueError, match="same"):
        evaluate(dict.fromkeys("abc", 9.0), dict.fromkeys("abd", (7, 7)))


def test_replay_preserves_paired_outcomes():
    study = replay()
    dev = study["dev"]["context"]
    other = study["other"]["context"]
    assert dev["observed"] == pytest.approx(2410 / 284)
    assert dev["absolute_error"] == pytest.approx(0.884895957)
    assert [g["trips"] for g in dev["groups"]] == [48, 47, 47]
    assert [g["passes"] for g in dev["groups"]] == [[23, 22], [28, 19], [32, 31]]
    assert other["observed"] == pytest.approx(4879 / 576)
    assert [g["passes"] for g in other["groups"]] == [[32, 37], [63, 53], [68, 60]]
