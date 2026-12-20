"""Training-only photos and both edits must stay separate from the benchmark."""

from collections import Counter

import pytest

from evals.selection import (
    coverage_audit,
    scale,
    seasons,
    supplement,
    validation_screen,
)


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


def test_two_independent_changes_cannot_share_slots_or_change_the_opening_pool():
    original = validation_screen.reference_order()
    pairs = {k: [r[:10], r[15:]] for k, r in original.items()}
    control = validation_screen.compare(original)
    assert seasons.compare_orders(pairs) == {"opening": control, "coverage": control}
    pairs["ams"][1][0] = original["ams"][0]
    with pytest.raises(ValueError, match="distinct"):
        seasons.compare_orders(pairs)
    pairs["ams"][0][0] = next(i for i in range(1, 101) if i not in original["ams"])
    with pytest.raises(ValueError, match="30-photo"):
        seasons.compare_orders(pairs)
    del pairs["ams"]
    with pytest.raises(ValueError, match="142"):
        seasons.compare_orders(pairs)


def test_additional_edits_match_existing_reliability_study():
    assert seasons.additional_edits(validation_screen.reference_order()) == {
        "hits": 1596,
        "edits_at_nine": 94,
        "trips_all_at_nine": 2,
        "unanimous": 51,
    }


def test_saved_comparisons_recover_both_votes_and_preserve_the_other_budget():
    runs = seasons.rankings()
    expected = {
        "half_year": (649, 1425, 1199, 1185, 144, 48, 1552),
        "both": (653, 1429, 1196, 1193, 142, 48, 1549),
        "refit": (646, 1429, 1202, 1196, 145, 50, 1584),
    }
    assert runs.keys() == expected.keys()
    for name, result in runs.items():
        opening = result["opening"]
        full = result["coverage"]
        short = opening["budgets"]
        long = full["budgets"]["30"]
        assert short["30"]["slots_replaced"] == 0
        assert full["budgets"]["10"]["slots_replaced"] == 0
        assert (
            short["5"]["hits"],
            short["10"]["hits"],
            long["by_editor"]["primary"],
            long["by_editor"]["repeat"],
            long["edits_at_nine"],
            long["trips_both_at_nine"],
            result["additional_edits"]["hits"],
        ) == expected[name]
        assert not opening["passes_short_screen"]
        assert not full["passes_full_screen"]
