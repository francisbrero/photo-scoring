import pytest

from evals.selection.rival_pilot import LETTERS, answers, qualifies, replay


def test_reversing_changes_the_photo_at_each_letter() -> None:
    fixed = LETTERS + LETTERS[::-1]
    result = answers(
        {
            "trip": {
                "keep": fixed * 2,
                "cut": LETTERS * 2 + fixed[::-1],
            }
        }
    )
    assert result["keep"] == {"count": [4] * 10, "photo": 20, "letter": 0}
    assert result["cut"] == {"count": [4] * 10, "photo": 10, "letter": 10}
    assert result["opposites"] == 30


@pytest.mark.parametrize("bad", [None, "A" * 39, "H" * 41, "K" * 40, ["A"] * 40])
def test_require_answers_to_both_questions(bad) -> None:
    with pytest.raises(ValueError):
        answers({"trip": {"keep": "A" * 40, "cut": bad}})


def test_pilot_counts_the_recovered_misses_only_with_sufficient_recall() -> None:
    assert qualifies(352, 0)
    assert qualifies(288, 40)
    assert not qualifies(351, 39)
    assert not qualifies(287, 98)


def test_frozen_answers_and_decisions_match_both_pilots() -> None:
    report = replay()
    letters = report["answers"]
    assert letters["opposites"] == 997
    assert letters["keep"]["photo"] == letters["cut"]["photo"] == 8
    assert letters["keep"]["letter"] == 206
    assert letters["cut"]["letter"] == 234
    assert sum(letters["keep"]["count"][-3:]) == 1197
    assert sum(letters["cut"]["count"][-3:]) == 1225
    thirty = report["results"]["30"]
    assert thirty["app"]["hits"] == 542
    assert thirty["all"]["hits"] == 423
    assert (thirty["all"]["gain"], thirty["all"]["lost"]) == (40, 159)
    assert thirty["control"]["hits"] == 180
    assert {name for name, row in thirty.items() if row.get("qualifies")} == {
        "question-attention",
        "question-value",
        "last-attention",
        "last-value",
        "all",
    }
