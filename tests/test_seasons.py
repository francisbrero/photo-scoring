"""Training-only photos and both edits must stay separate from the benchmark."""

from collections import Counter

import pytest

from evals.selection import coverage_audit, scale, seasons, supplement


def test_seasons_are_complete_paired_and_grouped():
    trips, edits = seasons.training()
    assert len(trips) == 224
    assert trips.keys().isdisjoint(seasons.previous())
    assert len({i for r in trips.values() for i in r["rows"]}) == 22400
    assert Counter(row["license"] for row in trips.values()) == {
        "CC BY": 135,
        "CC BY-SA": 89,
    }
    folds = supplement.folds(trips)
    assert Counter(folds.values()) == {0: 57, 1: 38, 2: 48, 3: 40, 4: 41}
    by_region = {r["region"]: folds[k] for k, r in trips.items()}
    assert len(by_region) == 115
    assert all(folds[k] == by_region[r["region"]] for k, r in trips.items())
    assert scale.agreement(edits) == {
        "trips": 224,
        "shared_five": 694,
        "shared_ten": 1420,
        "shared_thirty": 4988,
        "primary_ten_in_repeat_thirty": 2064,
        "repeat_ten_in_primary_thirty": 2057,
        "primary_trips_with_nine_in_repeat": 188,
        "repeat_trips_with_nine_in_primary": 178,
    }


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("rows", "unused source"),
        ("region", "Reserve regions"),
        ("credit", "new contributor"),
        ("collection", "new contributor"),
    ],
)
def test_seasons_reject_a_test_contributor_region_or_photo(field, message):
    trips, _ = seasons.training()
    held = next(iter(coverage_audit.manifest().values()))
    trips["y112"][field] = held[field]
    with pytest.raises(ValueError, match=message):
        seasons.validate(trips)


def test_seasons_reject_partial_data():
    trips, _ = seasons.training()
    del trips["h012"]
    with pytest.raises(ValueError, match="complete"):
        seasons.validate(trips)
