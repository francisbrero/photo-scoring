"""Independent contact-sheet edits used for development only."""

import pytest

from evals.selection import mosaic


def test_order_converts_both_choices_and_grades():
    key = "dev-04"
    order = mosaic.display(key)
    assert sorted(order) == list(range(1, 101))
    assert order != mosaic.display("dev-05")
    ballot = {
        "sheet": list(range(1, 31)),
        "four": list(range(100, 70, -1)),
        "individual": [0] * 99 + [4],
    }
    result = mosaic.decode(key, ballot, pilot=True)
    assert result["sheet"] == order[:30]
    assert result["four"] == order[-30:][::-1]
    assert sum(result["individual"]) == 4
    assert result["individual"][order[-1] - 1] == 4
    with pytest.raises(ValueError, match="types"):
        mosaic.decode(key, ballot, pilot=False)
    for invalid in [True, -1, 5, 0.1]:
        ballot["individual"][4] = invalid
        with pytest.raises(ValueError, match="grades"):
            mosaic.decode(key, ballot, pilot=True)
    with pytest.raises(ValueError, match="distinct"):
        mosaic.decode(key, {"sheet": [1] * 30}, pilot=False)


def test_presentation_trial_keeps_both_original_edits():
    summary = mosaic.audit()
    assert summary["sheet"] == {
        "edits": 64,
        "hits_at_5": 190,
        "hits_at_10": 386,
        "hits_at_30": 567,
        "passed": 42,
    }
    assert summary["four"] == {
        "edits": 64,
        "hits_at_5": 189,
        "hits_at_10": 408,
        "hits_at_30": 580,
        "passed": 49,
    }
    assert sum(row["matches"] for row in summary["individual"].values()) == 640
    assert sum(row["photos"] for row in summary["individual"].values()) == 3200
    assert summary["individual"][4] == {"photos": 17, "matches": 30}
    assert summary["all_sheets"] == {
        "edits": 474,
        "hits_at_5": 1416,
        "hits_at_10": 2904,
        "hits_at_30": 4261,
        "passed": 349,
    }
    assert "ams" not in mosaic.choices()
