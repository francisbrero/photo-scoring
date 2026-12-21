"""Verify that a sheet comparison follows the photograph across two layouts."""

import numpy as np
import pytest

from evals.selection import display, seasons, votes


def test_positions_are_inverse_permutations_and_do_not_reorder_the_answer():
    shuffled = display.positions("u001", "more-edits-v1")
    assert shuffled[93] == 0
    assert (np.argsort(shuffled) + 1).tolist() == votes.display_order("u001")
    keys = ["first", "second", "third", "fourth"]
    row = {k: list(range(1, 31)) for k in keys}
    a, b = display.observations({"u001": row})
    assert a.shape == (1, 5, 100, 2)
    assert np.array_equal(a[0, 1, :, 1], shuffled)
    assert np.all(b[0, :, 0, :] == 1)
    assert (b <= 10).sum() == 100
    assert not display.decisions(a, b <= 10).any()
    fake, answers = display.observations({"u001": row}, True)
    np.testing.assert_equal(b, answers)
    assert not np.array_equal(a, fake)


def test_counts_ignore_same_side_and_do_not_depend_on_editor_order():
    slots = np.array([[[[0, 50], [1, 51], [52, 2], [53, 3], [4, 5], [90, 91]]]])
    chosen = np.array([[[[1, 0], [0, 1], [1, 1], [0, 0], [1, 1], [1, 0]]]], dtype=bool)
    for step in (1, -1):
        p, y = slots[..., ::step], chosen[..., ::step]
        counts = display.counts(p, y, display.areas()["page_one"])
        assert counts.tolist() == [[1, 1, 1, 1]]
        row = display.summarize(counts, np.ones((3, 1)))
        assert row["difference"] == 0 and row["interval"] == [0, 0]
        table = display.decisions(p, y)
        assert table.sum() == 3 and table[0, 50] == table[51, 1] == table[90, 91] == 1


def test_equal_areas_and_symmetric_replies_do_not_give_a_direction():
    assert [v.sum() for v in display.areas().values()] == [50, 20, 20, 10, 10, 52, 8]
    table = np.ones((100, 100))
    for detailed in (False, True):
        v = display.fit(table, 1, cells=detailed)
        result = display.score(table, v)
        assert result["ties"] == 10000
        assert result["fraction"] is None
        assert result["loss"] == pytest.approx(np.log(2))
        biased = table.copy()
        biased[:50, 50:] += 3
        learned = display.fit(biased, 1, cells=detailed)
        assert min(learned[:50]) > max(learned[50:])
        assert display.score(biased, learned)["fraction"] == 0.8


def test_training_and_later_albums_reproduce_two_page_comparison():
    first = votes.training()
    later = seasons.training()[1]
    result = display.evaluate(first, later, control=False)
    for part, values in (
        ("earlier", [72094, 2348, 3516, 4278]),
        ("later", [11224, 286, 536, 691]),
    ):
        x = result[part][10]["areas"]["page_one"]
        assert [
            x[k] for k in ("pairs", "only_inside", "only_outside", "both")
        ] == values
        assert x["interval"][0] < x["difference"] < x["interval"][1] < 0
    test = result["later"][10]["models"]["additive"]
    assert (
        test["disagreements"] == 1640 and test["correct"] == 955 and test["ties"] == 7
    )
    assert test["loss"] == pytest.approx(0.663113, abs=0.000001)


def test_reject_overlapping_trips_and_invalid_votes():
    with pytest.raises(ValueError, match="separate"):
        display.evaluate({"a": {}}, {"a": {}}, control=False)
    with pytest.raises(ValueError, match="distinct"):
        display.observations({"a": {"primary": [1] * 30, "repeat": list(range(1, 31))}})
    with pytest.raises(ValueError, match="Unrecognized"):
        display.positions("x", "something")
