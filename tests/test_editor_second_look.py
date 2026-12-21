from fractions import Fraction

import pytest

from evals.selection import second_look as reduced


def test_hidden_choices_and_candidate_pools_do_not_depend_on_the_references():
    ballots = reduced.votes.training()
    sample = reduced.sample()
    assert sample[:4] == ["v092", "v085", "v126", "u034"]
    assert len(sample) == len(set(sample)) == 288
    for g in range(6):
        a, b = (reduced.layout(g, j) for j in (0, 1))
        assert set(a) == set(b) == set(sample[48 * g : 48 * (g + 1)])
        for k in a:
            known = {x: ballots[k][x] for x in ("first", "second")}
            possible = reduced.candidates(k, known)
            assert len(possible) == 50 and set(a[k]) == set(b[k]) == set(possible)
            initial = set(known["first"][:10] + known["second"][:10])
            assert not (possible.keys() & initial)
            assert set(known["first"] + known["second"]) <= initial | possible.keys()
            for photo, count in possible.items():
                assert count == sum(photo in x for x in known.values())
            assert sum(reduced.control(possible).values()) == 10


def test_remap_in_own_page_order_and_reject_invalid_answers():
    pages = [list(range(1, 11)) for _ in range(48)]
    a, b = reduced.responses([[pages, pages]])
    assert a["v031"][:5] == [26, 10, 80, 77, 91]
    assert b["u014"][:5] == [95, 88, 80, 71, 56]
    assert a["v031"] != b["v031"]
    with pytest.raises(ValueError):
        reduced.decode(0, 0, pages[:-1])
    for n in (False, 0, 2, 51, 2.0):
        pages[0][0] = n
        with pytest.raises(ValueError):
            reduced.decode(0, 0, pages)


def test_control_gives_equal_weight_within_the_cutoff():
    counts = dict(enumerate([2] * 4 + [1] * 15 + [0] * 31))
    top = reduced.control(counts)
    assert set(top[i] for i in range(4)) == {1}
    assert set(top[i] for i in range(4, 19)) == {Fraction(6, 15)}
    assert set(top[i] for i in range(19, 50)) == {0}
    assert set(reduced.control({i: 0 for i in range(50)}).values()) == {Fraction(1, 5)}


def test_inclusive_pilot_requirements_against_two_separate_edits():
    # The 20 tied candidates have a 50% chance of selection. Ten from each
    # reference remain eligible, six found per reviewer, four shared.
    prior = list(range(1, 31))
    row = {
        "first": prior,
        "second": prior,
        "third": list(range(11, 21)),
        "fourth": list(range(11, 21)),
    }
    original = {str(i): row for i in range(48)}
    one = {k: list(range(11, 17)) + [21, 22, 23, 24] for k in original}
    other = {k: [11, 12, 17, 18, 19, 20, 21, 22, 25, 26] for k in original}
    result = reduced.compare(original, one, other)
    assert result["shared"] == [96, 192]
    assert result["eligible"] == [0, 0, 960]
    assert result["found"] == [[0, 0, 576], [0, 0, 576]]
    assert result["control"] == [0, 0, 480]
    assert result["continue"]
    other["0"][7] = 27
    assert not reduced.compare(original, one, other)["continue"]
    other["0"][7] = 22
    other["0"][2] = 27
    assert not reduced.compare(original, one, other)["continue"]
    assert (
        reduced.compare(
            {k: {**row, "third": prior, "fourth": prior} for k in original}, one, other
        )["difference"]
        is None
    )


def test_pilot_counts_the_original_eligible_choices_and_stops():
    report = reduced.replay()
    assert set(report) == {"pilot"}
    pilot = report["pilot"]
    assert pilot["shared"] == [134, 288]
    assert pilot["eligible"] == [7, 64, 130]
    assert pilot["found"] == [[1, 32, 93], [1, 29, 92]]
    assert sum(pilot["control"]) == pytest.approx(125.54715155845187)
    assert not pilot["continue"]
