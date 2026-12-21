import pytest

from evals.selection import reasons


def identical_selections():
    return {str(i): list(range(1, 31)) for i in range(4)}


def test_sample_includes_all_picks_and_deterministic_fill():
    panel = identical_selections()
    panel["1"][0] = 80
    counts = reasons.sample("travel", panel)
    assert len(counts) == 24
    assert sum(counts.values()) == 40
    assert (counts[1], counts[2], counts[80]) == (3, 4, 1)
    assert max(counts) <= 100
    assert counts == reasons.sample("travel", dict(reversed(list(panel.items()))))
    assert reasons.sample("different", panel) != counts
    panel["1"][0] = 5
    with pytest.raises(ValueError):
        reasons.sample("travel", panel)
    with pytest.raises(ValueError):
        reasons.sample("travel", {"a": list(range(1, 31))})


def test_showing_each_frame_once_in_each_order_ignores_selection_votes():
    trips = {k: reasons.sample(k, identical_selections()) for k in ("travel", "other")}
    first, second = [reasons.order(trips, j) for j in (0, 1)]
    assert len(first) == len(set(first)) == 48
    assert set(first) == set(second)
    assert first != second
    trips["travel"][3] = 0
    assert reasons.order(trips, 0) == first
    with pytest.raises(ValueError):
        reasons.order(trips, 2)


def test_kappa_and_strength_are_separate():
    data = [(1, "A0", "A2"), (0, "C2", "C2"), (0, "A1", "C0"), (4, "C0", "C0")]
    stats = reasons.agreement(data)
    assert stats["same_reason"] == 3
    assert stats["kappa"] == 0.5
    assert stats["same_grade"] == 2
    assert stats["within_one"] == 3
    assert stats["grades_by_votes"][0] == [1, 1, 2]
    assert stats["use_reason"] and not stats["use_grade"]
    constant = reasons.agreement([(3, "B2", "B2")])
    assert constant["kappa"] is None
    assert not constant["use_reason"] and constant["use_grade"]


def test_reject_incomplete_inconsistent_or_invalid_reviews():
    panel = identical_selections()
    observations = [[i, "B1", "A1"] for i in reasons.sample("a", panel)]
    assert reasons.compare({"a": panel}, {"a": observations})["photos"] == 24
    with pytest.raises(ValueError):
        reasons.compare({"a": panel}, {"b": observations})
    for bad in [
        observations[:-1],
        observations[::-1],
        observations + [observations[0]],
    ]:
        with pytest.raises(ValueError):
            reasons.compare({"a": panel}, {"a": bad})
    for bad in ["", "AA", "D3", "Z1", 1, None]:
        with pytest.raises(ValueError):
            reasons.agreement([(2, bad, "C2")])
    with pytest.raises(ValueError):
        reasons.agreement([])


def test_frozen_reviews_cover_the_exact_training_sample():
    summary = reasons.replay()
    pilot, remaining, all_photos = (summary[k] for k in ("pilot", "remaining", "all"))
    assert (pilot["photos"], pilot["same_reason"], pilot["same_grade"]) == (
        576,
        477,
        472,
    )
    assert remaining["photos"] == 264 * 24
    for metric in ("photos", "same_reason", "same_grade", "within_one"):
        assert all_photos[metric] == pilot[metric] + remaining[metric]
    assert all_photos["same_reason"] == 5814
    assert all_photos["kappa"] == pytest.approx(0.8001526233)
    assert all_photos["same_grade"] == 5716
    assert all_photos["within_one"] == 6909
    zero, *selected = all_photos["grades_by_votes"]
    assert sum(zero) == 1707 * 2
    assert sum(map(sum, selected)) == 5205 * 2
    assert sum(v * sum(row) for v, row in enumerate(selected, 1)) == 288 * 4 * 10 * 2
