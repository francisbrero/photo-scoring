"""An editor fills the last fifteen slots without changing the app's first fifteen."""

from collections import Counter

import pytest

from evals.selection import completion, opening


def test_separate_shuffles_with_same_membership():
    pairs = opening.orders()
    groups = completion.assignments()
    seen = Counter()
    for group in groups:
        assert len({page.key for page in group}) == len(group) == 50
        for page in group:
            assert set(page.locked) == set(pairs[page.key][1])
            assert sorted(page.locked + page.candidates) == list(range(1, 101))
            seen[page.key, page.repeat] += 1
    assert set(seen.values()) == {1}
    assert {k for k, i in seen if i == 0} == completion.orders().keys()
    assert sum(i for k, i in seen) == 9
    first, repeat = completion.decode([[list(range(1, 16))] * 50 for _ in groups])
    for group in groups:
        for page in group:
            assert (first, repeat)[page.repeat][page.key] == page.candidates[:15]
    assert all(first[k] != repeat[k] for k in repeat)


@pytest.mark.parametrize("bad", [[], [3] * 15, [True], [0], [86], [1.0], [7]])
def test_require_valid_additions(bad):
    answers = [[list(range(1, 16))] * 50 for _ in range(3)]
    answers[1][49] = bad if len(bad) != 1 else bad + list(range(2, 16))
    with pytest.raises(ValueError, match="fifteen distinct"):
        completion.decode(answers)


def test_gain_and_loss_against_paired_edits():
    order = {"a": list(range(1, 101))}
    refs = {
        "a": {"primary": [*range(1, 9), 16, 31], "repeat": [*range(1, 8), 31, 32, 33]}
    }
    result = completion.compare(order, refs, {"a": list(range(31, 46))})
    assert result["locked"] == dict(primary=8, repeat=7, edits=0, both=0)
    assert result["app"] == dict(primary=9, repeat=7, edits=1, both=0)
    assert result["completed"] == dict(primary=9, repeat=10, edits=2, both=1)
    assert (result["gained"], result["lost"]) == (4, 1)
    assert result["difference_pp"] == 15
    assert result["interval_pp"] == [15, 15]
    with pytest.raises(ValueError, match="already included"):
        completion.compare(order, refs, {"a": list(range(15, 30))})


def test_frozen_edits_and_budgets():
    result = completion.audit()
    assert result["trips"] == 141
    assert result["app"] == dict(primary=1164, repeat=1169, edits=135, both=43)
    assert result["completed"] == dict(primary=1196, repeat=1198, edits=151, both=53)
    assert (result["gained"], result["lost"]) == (254, 193)
    assert result["agreement"] == dict(trips=9, shared_additions=86, change_in_hits=2)
    assert result["original"]["edits"] == 219
    assert result["shuffled"]["edits"] == 215
    assert result["mosaic"]["edits"] == 201
