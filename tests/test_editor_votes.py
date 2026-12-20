"""Keep the extra pair of training edits separate from both reference edits."""

from evals.selection import scale, supplement, votes


def test_training_only_votes_use_the_locked_shuffle_and_retain_originals():
    rows = votes.training()
    earlier = supplement.choices() | scale.training()[1]
    assert len(rows) == 288 and rows.keys() == earlier.keys()
    assert rows.keys().isdisjoint(supplement.VALIDATION_FOLDS)
    for k, row in rows.items():
        assert row["first"] == earlier[k]["primary"]
        assert row["second"] == earlier[k]["repeat"]
        assert sorted(votes.display_order(k)) == list(range(1, 101))
    assert votes.display_order("u001")[:9] == [94, 6, 48, 58, 82, 28, 17, 63, 26]


def test_same_order_and_different_orders_are_reported_both_ways():
    results = votes.comparisons()
    assert len(results) == 6
    same = results.pop("first vs third")
    assert [same["shared_five"], same["shared_ten"], same["shared_thirty"]] == [
        973,
        1937,
        6531,
    ]
    assert same["primary_ten_in_repeat_thirty"] == 2718
    assert same["repeat_ten_in_primary_thirty"] == 2717
    assert (
        sum(
            item["primary_ten_in_repeat_thirty"] + item["repeat_ten_in_primary_thirty"]
            for item in results.values()
        )
        == 26044
    )
    assert (
        sum(
            item["primary_trips_with_nine_in_repeat"]
            + item["repeat_trips_with_nine_in_primary"]
            for item in results.values()
        )
        == 2147
    )
