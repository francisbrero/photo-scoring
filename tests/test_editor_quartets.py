import pytest
from evals.selection import quartets as q


def test_reversal_changes_positions_only_and_preserves_every_photo():
    trips = ["u112", "v013"]
    a, b = [q.layout(trips, i) for i in range(2)]
    assert len(a) == len(b) == 50
    assert a != b
    assert {(k, j): row for k, j, row in a} == {(k, j): row[::-1] for k, j, row in b}
    for t in trips:
        assert sorted(f for k, j, row in a if k == t for f in row) == list(
            range(1, 101)
        )
    assert q.decode("AC", 0) == q.decode("DB", 1) == (0, 2)
    with pytest.raises(ValueError):
        q.layout(trips, -1)
    with pytest.raises(ValueError):
        q.layout(trips * 2, 0)


@pytest.mark.parametrize("token", ["", "C", "ADQ", "CA ", "CC", "BX", 15])
def test_bad_quartet_answer(token):
    with pytest.raises(ValueError):
        q.decode(token, 0)


def test_diagnostic_keeps_prefix_and_breaks_ties_by_rank():
    before = list(range(100, 0, -1))
    v = dict.fromkeys(before, 0)
    v[100] = -2
    v[60] = 2
    v[75] = 1
    v[83] = -2
    after = q.adjust(before, v)
    assert after[:15] == before[:15]
    assert set(before) == set(after)
    assert after.index(76) + 1 == after.index(60)
    assert after.index(60) < after.index(83)
    assert after.index(75) < after.index(76)
    with pytest.raises(ValueError):
        q.adjust(before[:99], v)


def test_canonical_counts_and_conditioned_agreement():
    rows = q.groups("u089")
    app = [i for row in rows for i in row]
    first = [r[0] for r in rows[:10]]
    second = [r[1] for r in rows[:10]]
    others = [r[j] for r in rows[:10] for j in [2, 3]]
    refs = {"u089": {"first": first + others, "second": second + others}}
    report = q.evaluate({"u089": ["AD" * 25, "DA" * 25]}, {"u089": app}, refs)
    assert report["favorite"] == report["cut"] == report["both"] == 25
    assert report["by_edit"][0] == dict(
        groups=10, app=10, first=10, second=10, missed=2, recovered_by_both=2
    )
    assert report["by_edit"][1]["app"] == report["by_edit"][1]["first"] == 0
    assert report["results"]["app"]["edit"] == [8, 8]
    assert report["positions"][0][1] == [0, 0, 0, 25]
    flipped = q.evaluate({"u089": ["AD" * 25, "AD" * 25]}, {"u089": app}, refs)
    assert flipped["reversed"] == 25 and flipped["both"] == 0
    assert flipped["results"]["votes"] == flipped["results"]["app"]
    with pytest.raises(ValueError):
        q.evaluate({"u089": ["AD" * 25, "DA" * 24]}, {"u089": app}, refs)


def test_reliability_and_lift_are_both_required():
    r = dict(
        app=dict(hits=542, edit=[270, 272]),
        votes=dict(hits=552, edit=[271, 281]),
        cyclic=dict(hits=542),
    )
    assert q.qualifies(800, 480, 360, r)
    assert not q.qualifies(800, 479, 360, r)
    assert not q.qualifies(800, 480, 359, r)
    assert not q.qualifies(800, 480, 360, r | dict(cyclic=dict(hits=543)))
    r["votes"]["edit"] = [270, 282]
    assert not q.qualifies(800, 480, 360, r)


def test_fixed_quartet_pilot():
    v = q.replay()
    assert v["groups"] == 800
    assert (v["favorite"], v["cut"], v["both"], v["reversed"]) == (629, 641, 508, 0)
    assert v["results"]["app"]["hits"] == 542
    assert v["results"]["votes"]["edit"] == [269, 281]
    assert v["results"]["cyclic"]["edit"] == [258, 265]
    assert sum(r["missed"] for r in v["by_edit"]) == 98
    assert not v["eligible"]
