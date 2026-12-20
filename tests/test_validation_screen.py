"""Exercise the development decision separately from the fresh experiment."""

import json
from pathlib import Path

import pytest

from evals.selection import repeatability, validation_screen


def test_released_thresholds_use_exact_matches_on_both_edits():
    reference = validation_screen.reference_order()
    row = validation_screen.compare(reference)
    assert not row["passes_short_screen"] and not row["passes_full_screen"]
    five, ten, thirty = row["budgets"].values()
    assert [a["choices"] for a in (five, ten, thirty)] == [1420, 2840, 2840]
    assert [a["hits"] for a in (five, ten, thirty)] == [657, 1419, 2410]
    assert five["by_editor"] == {"primary": 329, "repeat": 328}
    assert thirty["by_editor"] == {"primary": 1216, "repeat": 1194}
    assert thirty["by_fold"] == [479, 488, 471, 488, 484]
    assert thirty["trips_both_at_nine"] == 53
    assert thirty["edits_at_nine"] == 155
    for metrics in row["budgets"].values():
        assert metrics["slots_replaced"] == metrics["gained"] == metrics["lost"] == 0


def test_improvement_on_both_edits_can_still_fall_short_of_the_screen():
    path = Path(validation_screen.__file__).with_name("alternatives-orders.json")
    result = validation_screen.compare(json.loads(path.read_text(encoding="utf-8")))
    five, ten, thirty = result["budgets"].values()
    assert five["by_editor"] == {"primary": 342, "repeat": 336}
    assert five["gained"] == 92 and five["lost"] == 71
    assert ten["hits"] == 1431
    assert thirty["slots_replaced"] == 0
    assert not result["passes_short_screen"] and not result["passes_full_screen"]


@pytest.mark.parametrize("constrained", [True, False])
def test_opening_cannot_replace_any_frame_in_thirty(constrained):
    # Artificial upper bounds with advance knowledge of the answers.
    reference = validation_screen.reference_order()
    edits = repeatability.development_edits()
    artificial = {}
    for key, row in reference.items():
        first = edits[key]["primary"]
        repeat = edits[key]["repeat"]
        choices = first[:5] + repeat[:5] + first[5:] + repeat[5:] + row
        allowed = [i for i in choices if i in row] if constrained else choices
        artificial[key] = list(dict.fromkeys(allowed))[:30]
    result = validation_screen.compare(artificial)
    assert result["passes_short_screen"] == constrained
    assert result["passes_full_screen"] != constrained
    full = result["budgets"]["30"]
    assert full["hits"] == 2410 + full["gained"] - full["lost"]
    assert full["hits"] == (2410 if constrained else 2840)


@pytest.mark.parametrize("bad", [True, 101, 0, [], None, "20"])
def test_positions_must_be_exact_photo_numbers(bad):
    candidate = validation_screen.reference_order()
    candidate["ams"][0] = bad
    with pytest.raises(ValueError, match="30 distinct"):
        validation_screen.compare(candidate)


def test_missing_trip_duplicate_photo_and_unexpected_test_trip_fail():
    candidate = validation_screen.reference_order()
    original = candidate.pop("ams")
    with pytest.raises(ValueError, match="142"):
        validation_screen.compare(candidate)
    candidate["z069"] = original
    with pytest.raises(ValueError, match="142"):
        validation_screen.compare(candidate)
    candidate["ams"] = candidate.pop("z069")
    candidate["ams"][-1] = original[0]
    with pytest.raises(ValueError, match="30 distinct"):
        validation_screen.compare(candidate)


def test_detail_comparisons_read_the_opening_and_coverage_separately():
    path = Path(validation_screen.__file__).with_name("detail-orders.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    report = validation_screen.compare_experiments(data)
    expected = {
        "linear": (669, 1425, 1214, 1198, 155, 55),
        "whole": (668, 1431, 1217, 1196, 156, 53),
        "grid": (667, 1431, 1215, 1195, 153, 53),
    }
    assert report.keys() == expected.keys()
    for name, run in report.items():
        opening = run["opening"]["budgets"]
        full = run["coverage"]["budgets"]
        assert opening["30"]["slots_replaced"] == 0
        assert full["10"]["slots_replaced"] == 0
        assert (
            opening["5"]["hits"],
            opening["10"]["hits"],
            full["30"]["by_editor"]["primary"],
            full["30"]["by_editor"]["repeat"],
            full["30"]["edits_at_nine"],
            full["30"]["trips_both_at_nine"],
        ) == expected[name]
        assert not run["opening"]["passes_short_screen"]
        assert not run["coverage"]["passes_full_screen"]


@pytest.mark.parametrize("runs", [None, [], {}, {" ": {}}, {1: {}}])
def test_named_comparisons_require_nonempty_names(runs):
    with pytest.raises(ValueError, match="experiment names"):
        validation_screen.compare_experiments(runs)
