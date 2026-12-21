"""Verify the frozen blind review separately from exact photo recall."""

import pytest

from evals.selection.joint_review import replay, summarize


def test_replay_changed_sets():
    results = replay()
    a, b = results["development"], results["training"]
    assert a["total"] == 142 and b["total"] == 288
    assert a["changed"] == 104 and b["changed"] == 208
    assert a["first"] == [46, 58, 0] and a["second"] == [49, 55, 0]
    assert b["first"] == [92, 115, 1] and b["second"] == [94, 113, 1]
    assert (a["table"][0][0], a["table"][1][1]) == (36, 45)
    assert (b["table"][0][0], b["table"][1][1], b["table"][2][2]) == (70, 91, 1)
    assert a["repeats"] == [12, 6] and a["substitutes"] == [1, 1]
    assert b["repeats"] == [24, 18] and b["same_pair"] == [22, 16]


def test_an_order_change_is_not_a_new_set():
    r = [1, 2, 3, 4, 5]
    assert not summarize({"one": [r, r[::-1], []]})["changed"]


@pytest.mark.parametrize(
    "bad",
    [
        [[0, [1, 1, 6], [0], 1], [1, [0], [0], 0]],
        [[0, [1, 2, 2], [0], 1], [1, [0], [0], 0]],
        [[0, [0], [0], 0], [1, [0], [0], 0]],
        [[0, [0], [0], 0]],
        [[0, [0], [0], 0], [True, [0], [0], 1]],
    ],
)
def test_review_integrity(bad):
    with pytest.raises(ValueError):
        summarize({"one": [[1, 2, 3, 4, 5], [2, 3, 4, 5, 6], bad]})
