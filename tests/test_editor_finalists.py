from collections import Counter

import numpy as np
import pytest

from evals.selection import finalists, stories


@pytest.fixture
def ballots():
    return {
        label: list(range(i + 1, i + 31))
        for label, i in zip(
            ("first", "second", "third", "fourth"), (0, 3, 5, 10), strict=True
        )
    }


def setup_pairs(ballots):
    x = np.ones((10, 100, 100))
    before = stories.sample("u022", x)
    drawn = finalists.sample("u022", x, ballots)
    previous = [[p.left for p in before], [p.right for p in before]]
    labels = {"opening": "o", "appearance": "v", "subject": "s", "alternatives": "a"}
    rows = [
        [p.left for p in drawn],
        [p.right for p in drawn],
        "".join(labels[p.stratum] for p in drawn),
        "0L" * 20,
        "0R" * 20,
    ]
    return x, previous, drawn, rows


def test_tied_views_are_consistent_and_novel(ballots):
    x, previous, pairs, rows = setup_pairs(ballots)
    assert pairs == finalists.sample("u022", x, dict(reversed(list(ballots.items()))))
    assert Counter(rows[2]) == Counter(o=6, v=5, s=5, a=4)
    seen = {frozenset(p) for p in zip(*previous, strict=True)}
    for p in pairs:
        assert frozenset(p[:2]) not in seen
        seen.add(frozenset(p[:2]))
    finalists.validate("u022", rows, ballots, previous)


def test_sampling_requires_valid_edits(ballots):
    x = np.ones((10, 100, 100))
    with pytest.raises(ValueError):
        finalists.sample("u022", x, {"first": []})
    ballots["second"] = [5] * 30
    with pytest.raises(ValueError):
        finalists.sample("u022", x, ballots)


def test_agreement_input_validation(ballots):
    _, previous, _, rows = setup_pairs(ballots)
    a, b, groups, first, second = rows
    with pytest.raises(ValueError):
        finalists.validate("u022", [a, b, groups, first, second[2:]], ballots, previous)
    with pytest.raises(ValueError):
        finalists.validate("u022", [a, b, "s" * 20, first, second], ballots, previous)
    with pytest.raises(ValueError):
        finalists.validate("u022", rows, ballots, [b, a])
    with pytest.raises(ValueError):
        finalists.validate(
            "u022", [[100] + a[1:], b, groups, first, second], ballots, previous
        )
    with pytest.raises(ValueError):
        finalists.validate(
            "u022", [[True] + a[1:], b, groups, first, second], ballots, previous
        )
    i = groups.index("a")
    a[i], b[i] = 2, 1
    with pytest.raises(ValueError):
        finalists.validate("u022", rows, ballots, previous)


def test_pilot_order_is_reproducible():
    keys = [f"u{i:03}" for i in range(1, 97)] + [f"v{i:03}" for i in range(1, 193)]
    assert finalists.pilot_order(keys) == finalists.pilot_order(keys[::-1])
    assert len(set(finalists.pilot_order(keys)[:24])) == 24


def test_wrong_side_or_row_changes_the_meaning_of_a_vote(ballots):
    _, previous, _, rows = setup_pairs(ballots)
    a, b, groups, first, second = rows
    with pytest.raises(ValueError, match="display order"):
        finalists.validate("u022", [b, a, groups, first, second], ballots, previous)
    with pytest.raises(ValueError, match="display order"):
        finalists.validate(
            "u022", [a[::-1], b[::-1], groups[::-1], first, second], ballots, previous
        )
