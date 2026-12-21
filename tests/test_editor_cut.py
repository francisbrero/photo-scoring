import pytest

from evals.selection.cut import Decision, decode, summarize


def test_recover_first_and_second_display_order():
    # Directly checked against the sealed display manifest for each review.
    assert decode("x053", 24, 33, "1L", "0R", additional=False).keep == (33, 33)
    assert decode("x050", 36, 62, "2R", "1R", additional=False).keep == (62, 36)
    assert decode("x036", 19, 27, "0L", "0T", additional=True).keep == (27, None)
    assert decode("x033", 63, 81, "1L", "2L", additional=True).keep == (63, 81)


@pytest.mark.parametrize(
    "a, b, grade", [(1, 1, "2L"), (0, 3, "1T"), (3, 5, "0"), (7, 9, "0J")]
)
def test_bad_row(a, b, grade):
    with pytest.raises(ValueError):
        decode("a", a, b, grade, "2R", additional=False)


def test_matched_comparison_requires_one_survivor_and_agreement():
    rows = [
        Decision("a", 1, 2, (1, 1), keep)
        for keep in ((1, 1), (2, 2), (2, 1), (1, None), (None, None))
    ]
    app = {"a": [2, *range(3, 32), 1]}
    edits = {"a": {"primary": [1], "repeat": [2, 3, 4, 5, 6, 1]}}
    result = summarize(rows, app, edits)
    assert result["two_ties"] == result["one_tie"] == result["different_choice"] == 1
    assert result["non_ties"] == 7
    assert result["same_choice"] == 2 and result["same_higher"] == 1
    assert result["votes_for_higher"] == 3
    assert result["app_30_on_agreement"] == dict(
        both=0, preferred=1, other=1, neither=0
    )
    primary = result["edit"]["primary-5"]
    repeat = result["edit"]["repeat-5"]
    assert primary["lower"] == repeat["higher"] == 5
    assert primary["preferred"] == primary["other"] == 1
    assert primary["reviewers_only"] == primary["both_wrong"] == 1
    assert repeat["app_only"] == repeat["both_right"] == 1
    assert result["edit"]["repeat-10"]["both"] == 5
