import json
from collections import Counter
from pathlib import Path

import pytest

from evals.selection import pair_pilot as pilot


def test_frozen_pilot_counts_the_two_windows_separately():
    file = Path(pilot.__file__).with_name("pair-pilot.json")
    report = pilot.compare(json.loads(file.read_text(encoding="utf-8")))
    fields = ("pairs", "valid", "stable", "decisions", "wins", "ties", "original_wins")
    assert [report["opening"][key] for key in fields] == [
        576,
        1152,
        507,
        288,
        173,
        1,
        220,
    ]
    assert [report["coverage"][key] for key in fields] == [
        1080,
        2160,
        935,
        298,
        171,
        2,
        215,
    ]
    assert all(report[name]["eligible"] for name in pilot.WINDOWS)


def matches() -> list:
    return [[[i + 1, 4 + (i + j) % 3, 1, -1, 3] for i in range(3)] for j in range(3)]


def test_preference_follows_the_image_after_swapping():
    rows = matches()
    rows[0][0][2:] = [1, 2, 1]
    rows[1][0][2:] = [-2, 2, 3]
    rows[2][0][2:] = [1, 1, 3]
    totals = pilot.tally(rows, 3, Counter({1: 2, 2: 1}))
    assert totals["pairs"] == 9
    assert totals["valid"] == 17
    assert totals["stable"] == 7
    assert totals["decisions"] == totals["original_wins"] == 6
    assert totals["wins"] == 3
    assert totals["ties"] == 1
    assert not pilot.passes(totals)
    totals["valid"] += 1
    assert pilot.passes(totals)


def test_pilot_minimums_and_strict_win():
    counts = Counter(pairs=10, valid=19, stable=7, wins=3, ties=1, decisions=6)
    assert pilot.passes(counts)
    for field in ("valid", "stable", "ties"):
        short = counts.copy()
        short[field] -= 1
        assert not pilot.passes(short)
    assert not pilot.passes(Counter(pairs=10, valid=20, stable=10))


def test_a_preference_for_the_same_slot_counts_as_unstable():
    rows = matches()
    for assignment in rows:
        for record in assignment:
            record[2:4] = [-1, -2]
    totals = pilot.tally(rows, 3, Counter({1: 2}))
    assert totals["wins"] == totals["decisions"] == 3
    assert totals["stable"] == 0
    assert not pilot.passes(totals)


def test_exact_pairings_and_margin_validation():
    rows = matches()
    rows[2] = rows[0]
    with pytest.raises(ValueError, match="Repeated pair"):
        pilot.tally(rows, 3, Counter())
    rows = matches()
    rows[1][0][0] = 8
    with pytest.raises(ValueError, match="halves"):
        pilot.tally(rows, 3, Counter())
    rows = matches()
    rows[2][2][2] = float("nan")
    with pytest.raises(ValueError, match="margin"):
        pilot.tally(rows, 3, Counter())
    with pytest.raises(ValueError, match="24 training"):
        pilot.compare({})
