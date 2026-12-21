"""Validate side assignments, disjoint flags and the requirements for a new comparison."""

import struct
from itertools import combinations

import pytest

from evals.selection import repeat_check as audit
from evals.selection.repeat_calibration import Rule


def pool():
    rows = []
    for i, j in list(combinations(range(30), 2))[:30]:
        rows.append([i, j, struct.pack("<e", 0.75).hex()])
    return rows


def test_replay_disjoint_pairs_only_inside_current_budget():
    pairs = [
        (1, 7),
        (7, 8),
        (2, 7),
        (1, 3),
        (2, 4),
        (1, 2),
        (4, 5),
        (5, 6),
        (9, 10),
        (11, 12),
        (13, 14),
        (15, 16),
    ]
    r = audit.Review(list(range(1, 31)), pairs, 11)
    assert r.flagged(5) == [(1, 3), (2, 4)]
    assert r.flagged(30) == [(1, 7), (2, 4), (5, 6), (9, 10), (11, 12)]
    assert r.opening == set(combinations(range(1, 6), 2))
    assert r.flagged(1) == []


def test_recompute_candidates_preserves_ties_and_cutoff():
    rows = pool()
    order = list(range(30, 0, -1))
    v = audit.review(order, rows, Rule((0.0, 1.0), 0.75, 0, 0))
    assert v.above == 30
    assert v.candidates[0] == (29, 30)
    assert v.flagged(30) == [(29, 30)]
    assert not audit.review(order, rows, Rule((0.0, 1.0), 0.8, 0, 0)).flagged(30)
    for bad in [
        rows[:-1],
        rows[::-1],
        rows[1:] + [rows[-1]],
        [[0, 1, "007e"]] + rows[1:],
        [[0, 30, "0012"]] + rows[1:],
    ]:
        with pytest.raises(ValueError):
            audit.review(order, bad, Rule((0.0, 1.0), 0.75, 0, 0))


def test_opposite_sides_and_exact_matching():
    import hashlib

    digest = hashlib.sha256(b"repeat-compare-v1/h001/3/8/side").digest()
    a, b = (8, 3) if digest[0] < 128 else (3, 8)
    pairs = {(3, 8)}
    t = audit.read_votes("h001", [[a, b, "1L", "2R"]], pairs)[3, 8]
    assert t.agreed and t.picks == (a, a)
    t = audit.read_votes("h001", [[a, b, "1R", "0T"]], pairs)[3, 8]
    assert not t.agreed and t.picks == (b, None)
    for bad in [
        [],
        [[a, b, "1L", "3R"]],
        [[b, a, "1L", "1L"]],
        [[a, b, "2L", "0T"]] * 2,
    ]:
        with pytest.raises(ValueError):
            audit.read_votes("h001", bad, pairs)


def test_require_precision_and_total_and_lower_bound():
    full = dict(flags=100, trips=40, precision=0.85, interval=[0.80, 0.90])
    small = dict(flags=20, precision=0.8)
    assert audit.qualifies(small, full)
    assert not audit.qualifies(dict(flags=20, precision=0.79), full)
    assert audit.qualifies(dict(flags=19, precision=0.79), full)
    for bad in [
        dict(flags=99),
        dict(trips=39),
        dict(precision=0.84),
        dict(interval=[0.79, 0.9]),
    ]:
        assert not audit.qualifies(small, full | bad)


def test_one_trial_per_trip_in_bootstrap():
    order = list(range(1, 31))
    easy = audit.Review(order, [(1, 2)], 1)
    hard = audit.Review(order, [(1, 2), (3, 4)], 2)
    first = audit.Judgment(1, 2, (2, 2))
    other = audit.Judgment(0, 1, (3, 4))
    answers = {(1, 2): first, (3, 4): other}
    d = audit.summary([(easy, answers), (hard, answers)], 30)
    assert d["agreed"] == 2
    assert d["flags"] == 3
    assert d["interval"] == [0.5, 1.0]
    assert d["prefer_lower"] == 2
    assert d["disagree_on_choice"] == 1


def test_fixed_check_on_96_additional_trips():
    result = audit.replay()
    assert result["pairs"] == 2880
    assert result["agree_on_repeat"] == 2697
    assert result["agree_on_grade"] == 2639
    assert result["agree_on_choice"] == 2380
    for mode, counts in {
        "apple": [(51, 44, 92, 20), (336, 299, None, 122)],
        "apple-scenes": [(5, 5, 4, 1), (275, 256, None, 82)],
    }.items():
        assert result[mode]["eligible"]
        for budget, expected in zip(("opening", "full"), counts, strict=True):
            r = result[mode][budget]
            assert (
                r["flags"],
                r["agreed"],
                r["missed_in_five"],
                r["prefer_lower"],
            ) == expected
