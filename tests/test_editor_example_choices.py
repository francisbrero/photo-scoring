import numpy as np
import pytest
from evals.selection.example_choices import (
    advance,
    center,
    neighbors,
    pair,
    examples,
    scores,
)


def test_unit_frame_has_same_vote_even_with_different_norm():
    np.testing.assert_allclose(
        center(np.array([[100, 0], [0, 2]])), np.array([1.0, 1.0]) / np.sqrt(2)
    )
    with pytest.raises(ValueError):
        center(np.array([[1.0, 0.0], [-1.0, 0.0]]))


def test_hides_other_pilot_and_entire_region_before_ordering():
    folds = dict(a=1, b=2, c=1, d=3, e=4, f=3, g=3)
    v = {
        k: np.array([1.0, float(r)])
        for k, r in zip(folds, [0, 0, 0, 4, 2, 2, 3], strict=True)
    }
    assert neighbors("a", {"a", "b"}, folds, v) == ["e", "f", "g"]
    with pytest.raises(ValueError):
        neighbors("a", {"a", "b", "d", "f"}, folds, v)
    with pytest.raises(ValueError):
        neighbors("d", {"a", "b"}, folds, v)


def test_best_agreed_five_then_closest_unselected():
    x = np.eye(100)
    x[31] = x[30] = x[28] = x[4]
    a = list(range(1, 31))
    b = [5, 4, 3, 2, 1, *range(6, 31)]
    # Equal votes resolve by digest. Photo 29 is too close but already selected.
    assert pair(x, a, b) == (1, 31)
    a[0], a[9] = a[9], a[0]
    b[1:5] = [88, 89, 90, 91]
    assert pair(x, a, b) == (5, 31)
    with pytest.raises(ValueError):
        pair(x, a, b[:-1])
    with pytest.raises(ValueError):
        pair(x, a, [1] * 30)


def test_decide_with_ten_then_thirty():
    x = np.eye(100)
    a = list(range(1, 31))
    b = [31, 32, 33, 34, 35, 3, 2, 4, 5, 36, 1, *range(37, 56)]
    assert pair(x, a, b)[0] == 2
    b[5:9] = [56, 57, 58, 59]
    assert pair(x, a, b)[0] == 1


def test_swapping_labels_cannot_rearrange_the_photographs():
    rows = [("b", 3, 5), ("d", 4, 6), ("e", 7, 8)]
    forward = examples(rows, False, False)
    assert forward == [
        ("b", 3, True),
        ("b", 5, False),
        ("d", 6, False),
        ("d", 4, True),
        ("e", 7, True),
        ("e", 8, False),
    ]
    assert examples(rows, True, False) == forward[::-1]
    assert examples(rows, False, True) == [(k, i, not yes) for k, i, yes in forward]
    assert examples(rows, True, True) == examples(rows, False, True)[::-1]
    with pytest.raises(ValueError):
        examples([rows[0]] * 3, False, False)


def test_cancel_common_photo_evidence_and_respect_both_controls():
    x = np.array([[7.0, 6.0, 2.0, 1.0, -1.0], [5.0, 7.0, 3.0, 1.0, 9.0]])
    out = scores(x)
    np.testing.assert_equal(out["correct"], [4, 5])
    np.testing.assert_equal(out["difference"], [4, 0])
    np.testing.assert_equal(scores(x + 8.0)["difference"], out["difference"])
    with pytest.raises(ValueError):
        scores(x[:, :4])
    assert advance("correct", 352, 23, 330, 337)
    assert not advance("difference", 352, 40, 338, 333)
    assert not advance("forward", 500, 75, 325, 332)
    assert not advance("correct", 351, 39, 300, 310)
    assert advance("difference", 288, 40, 273, 268)


def test_examples_pilot_matches_the_frozen_orders_and_both_controls():
    from evals.selection.example_choices import replay

    rows = replay()
    expected = {
        "app": (134, 313, 542, 0, 0),
        "alone": (36, 109, 290, 35, 287),
        "forward": (41, 141, 321, 41, 262),
        "reverse": (55, 143, 318, 41, 265),
        "correct": (48, 146, 335, 41, 248),
        "inverted": (46, 146, 326, 44, 260),
        "difference": (27, 104, 253, 33, 322),
    }
    assert set(rows["30"]) == expected.keys()
    for name, (five, ten, thirty, gain, lost) in expected.items():
        assert rows["5"][name]["hits"] == five
        assert rows["10"][name]["hits"] == ten
        hit = rows["30"][name]
        assert (hit["hits"], hit["gain"], hit["lost"]) == (thirty, gain, lost)
        assert not hit["qualifies"]
        assert hit["passes"] == (31 if name == "app" else 0)
