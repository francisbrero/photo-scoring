"""Short edits only count if their gain survives comparison on new contributors."""

import pytest

from evals.selection import joint_audit as audit

A, B = audit.METHODS


@pytest.fixture
def example():
    row = {}
    edits = {}
    for k in ("z084", "z085"):
        initial = list(range(1, 101))
        if k == "z085":
            initial[8:10], initial[30:32] = initial[30:32], initial[8:10]
        trial = initial.copy()
        if k == "z084":
            initial[0], initial[29] = initial[29], initial[0]
        row[k] = {"orders": {A: initial, B: trial}, "pairs": {A: [[2, 3]], B: [[2, 3]]}}
        edits[k] = {
            "primary": list(range(1, 11)),
            "same": [30, 2, 3, 4, 5, 6, 7, 8, 9, 10],
        }
    return row, edits


def test_gain_at_five_does_not_make_pooled_ninety_a_pass(example):
    result = audit.compare(*example)
    assert result["passed_short_edit_checks"]
    assert not result["met_recall_goal"]
    after = result["scores"][B]["primary"]["total"]
    assert after["hits"] == 18 and after["passed"] == 1
    assert (
        result["scores"][B]["same"]["total"]["hits_in_ten"]
        < result["scores"][A]["same"]["total"]["hits_in_ten"]
    )
    assert result["changes"]["five_best_in_five"] == {
        "percentage_points": 10.0,
        "interval_95": [0.0, 20.0],
        "better": 1,
        "same": 1,
        "worse": 0,
    }


@pytest.mark.parametrize("ix", [0, 9, 29, 30, 39, 99])
def test_after_thirty_neither_members_nor_later_order_can_change(example, ix):
    orders, _ = example
    v = orders["z084"]["orders"][B]
    j = 54
    v[ix], v[j] = v[j], v[ix]
    with pytest.raises(ValueError, match="protected"):
        audit.compare(*example)


@pytest.mark.parametrize(
    "pairs",
    [[[4, 5]], [[3, 2]], [[2, 2]], [[2, 3], [2, 3]], [], [[3, 30]], [[True, 3]], 2],
)
def test_pair_grade_validation_and_no_new_pairs(example, pairs):
    orders, _ = example
    orders["z084"]["pairs"][B] = pairs
    with pytest.raises(ValueError):
        audit.compare(*example)


def test_needs_a_strict_gain_and_no_loss_at_ten(example):
    orders, _ = example
    trial = orders["z084"]["orders"][B]
    trial[6:8], trial[10:12] = trial[10:12], trial[6:8]
    assert not audit.compare(*example)["passed_short_edit_checks"]
    orders["z084"]["orders"][B] = orders["z084"]["orders"][A].copy()
    assert not audit.compare(*example)["passed_short_edit_checks"]


def test_never_skip_an_unscored_photo_or_a_trip(example):
    orders, _ = example
    v = orders["z085"]["orders"][A]
    v.pop()
    with pytest.raises(ValueError):
        audit.compare(*example)
    del orders["z085"]
    with pytest.raises(ValueError):
        audit.compare(*example)


def test_twenty_backup_choices_cannot_help_the_reference(monkeypatch, example):
    orders, edits = example

    def read(name):
        if name == "edits":
            return {k: {"primary": v["primary"]} for k, v in edits.items()}
        return {
            k: {"same": list(range(1, 31)), "shuffled": list(range(30, 0, -1))}
            for k in edits
        }

    monkeypatch.setattr(audit, "_read", read)
    answers = audit.answers(set(orders))
    assert answers["z084"]["shuffled"] == list(range(30, 20, -1))
    result = audit.compare(orders, answers)
    assert result["scores"][B]["shuffled"]["total"]["hits_in_ten"] == 0
    with pytest.raises(ValueError):
        audit.answers({"z084"})


def test_locked_sample_checks_old_contributors_and_size_study_rows(monkeypatch):
    trips = audit.manifest()
    assert len(trips) == 12
    assert len({r["region"] for r in trips.values()}) == 8
    monkeypatch.setattr(audit, "_read", lambda _: trips)
    record = trips["z084"]
    sample = next(iter(audit.folder_sizes.manifest().values()))
    previous = next(iter(audit.seasons.previous().values()))
    for key, value in [
        ("rows", sample["rows"][:1] + record["rows"][1:]),
        ("region", "0" * 64),
        ("license", "missing"),
        ("credit", previous["credit"]),
        ("collection", trips["z085"]["collection"]),
    ]:
        original = record[key]
        record[key] = value
        with pytest.raises(ValueError):
            audit.manifest()
        record[key] = original
