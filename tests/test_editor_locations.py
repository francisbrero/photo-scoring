import pytest
from evals.selection import locations as loc


def test_point_agreement_separates_global_responses_and_diagonal_neighbors():
    rows = [("A1", "A1"), ("B2", "C3"), ("D4", "XX"), ("XX", "XX"), ("B1", "D1")]
    v = loc.agreement(rows)
    assert (
        v["exact"],
        v["global_pair"],
        v["local"],
        v["local_exact"],
        v["adjacent"],
    ) == (2, 1, 3, 1, 2)
    assert v["off_center"] == 4 and v["eligible"]
    assert v["local_expected"] == pytest.approx(1 / 9)
    assert v["kappa"] == pytest.approx((10 - 3) / (25 - 3))
    assert loc.agreement((b, a) for a, b in rows) == v


def test_always_center_and_always_global_do_not_qualify():
    for cell in ("B2", "A1", "XX"):
        r = loc.agreement([(cell, cell)] * 60)
        assert not r["eligible"] and r["kappa"] is None
    assert not loc.agreement([(k, k) for k in loc.CENTER])["eligible"]
    assert loc.agreement([(k, k) for k in loc.CELLS])["eligible"]
    assert loc.agreement([("XX", "XX")])["local_expected"] is None


def test_sharing_global_labels_cannot_hide_independent_local_answers():
    local = [(a, b) for a in loc.CELLS for b in loc.CELLS]
    v = loc.agreement(local + [("XX", "XX")] * 160)
    assert v["kappa"] > 0.25
    assert v["local_exact"] / v["local"] == v["local_expected"]
    assert not v["eligible"]


@pytest.mark.parametrize(
    "row",
    [("A0", "B2"), ("C1", "2C"), ("X", "XX"), ("AB", "D4"), ("B2", 1), ("b1", "D1")],
)
def test_bad_locations(row):
    with pytest.raises(ValueError):
        loc.agreement([row])


def test_reshuffling_keeps_the_same_training_photos():
    a, b = (loc.layout(0, i) for i in range(2))
    assert len(a) == len(b) == 36
    assert a != b
    assert all(len(sheet) == 16 for sheet in a + b)
    first = {entry for sheet in a for entry in sheet}
    assert len(first) == 576 and first == {entry for sheet in b for entry in sheet}
    assert {k for k, _ in first} == {f"u{i:03}" for i in range(1, 25)}
    assert len(loc.layout(6, 1)) == 66
    with pytest.raises(ValueError):
        loc.layout(7, 0)
    with pytest.raises(ValueError):
        loc.layout(0, 2)


def test_partial_or_misaligned_replies_rejected():
    with pytest.raises(ValueError):
        loc.measure({})
    keys = {f"u{i:03}" for i in range(1, 25)}
    with pytest.raises(ValueError):
        loc.measure({k: [[2, "A1", "C2"]] for k in keys})


def test_fixed_location_pilot():
    report = loc.replay()["pilot"]
    total = report["total"]
    assert (total["photos"], total["exact"], total["local"], total["local_exact"]) == (
        576,
        417,
        542,
        398,
    )
    assert total["off_center"] == 289 and total["adjacent"] == 514
    assert total["eligible"] and total["kappa"] == pytest.approx(0.680202248)
    assert total["local_expected"] == pytest.approx(0.147894228)
    assert sum(v["photos"] for v in report["by_reason"].values()) == 576


def test_location_ballots_still_match_the_frozen_training_sample():
    report = loc.replay()
    more = report["remaining"]["total"]
    total = report["all"]["total"]
    assert (more["photos"], more["exact"], more["local"], more["local_exact"]) == (
        6336,
        4497,
        5913,
        4315,
    )
    assert more["off_center"] == 2496
    assert not more["eligible"]
    assert (total["photos"], total["local"], total["local_exact"]) == (6912, 6455, 4713)
    assert total["kappa"] == pytest.approx(0.659601697)
    assert sum(v["photos"] for v in report["all"]["by_reason"].values()) == 6912
