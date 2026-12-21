"""Separate hindsight, expanded review and the fixed-budget decision."""

from evals.selection.miss_audit import replay, summarize


def test_repeated_settings_only_count_once_per_file():
    before = ((1, 2, 3, 4, 5),)
    other = ((1, 2, 3, 4, 6),)
    swapped = ((1, 2, 3, 5, 6),)
    report = summarize(
        5,
        before,
        [({1, 2, 5, 6, 8}, {1, 2, 3, 6, 8})],
        [{other, swapped}, {before}],
        [{6}],
    )
    assert report["misses_by_files_recovering"] == {0: 2, 1: 2}
    assert report["counts"]["distinct_misses"] == 2
    assert report["counts"]["distinct_unrecovered"] == 1
    assert report["counts"]["four_missed"] == 1
    assert report["counts"]["four_unrecovered"] == 0
    assert report["union_slots"]["total"] == 6


def test_editors_can_need_incompatible_replacements():
    base = tuple(range(1, 31))
    left = (base[:-1] + (31,),)
    right = (base[:-1] + (32,),)
    joint = set(range(1, 9))
    report = summarize(
        30,
        (base,),
        [(joint | {31, 33}, joint | {32, 34})],
        [{left, right}],
        [joint],
    )
    counts = report["counts"]
    assert counts["released"] == 16
    assert counts["best_by_trip"] == 17
    assert counts["same_run_passes"] == 1
    assert counts["independent_passes"] == 2
    assert counts["both_pass"] == 0
    assert counts["union_both"] == 1
    assert report["union_slots"]["total"] == 32


def test_replay_of_saved_development_decisions():
    report = replay()
    assert len(report["runs"]) == 23
    assert sum(report["runs"].values()) == 230
    assert not report["qualified"]
    for budget, distinct, released, best, upper, absent in [
        ("5", 223, 657, 685, 815, 519),
        ("30", 202, 2410, 2419, 2552, 206),
    ]:
        data = report[budget]
        counts = data["counts"]
        histogram = data["misses_by_files_recovering"]
        assert data["distinct_decisions"] == distinct
        assert data["best_one_run"] == best
        assert counts["released"] == released
        assert counts["best_by_trip"] == upper
        assert sum(histogram.values()) + released == counts["choices"]
        assert histogram[0] == counts["choices"] - counts["union_hits"] == absent
    full = report["30"]
    assert full["counts"]["both_pass"] == 79
    assert full["counts"]["four_unrecovered"] == 6
    assert full["union_slots"]["total"] == 5995


def test_expanded_archive_separates_hindsight_from_fixed_budget_recall():
    data = replay(all_frozen=True)
    assert len(data["runs"]) == 59 and sum(data["runs"].values()) == 680
    assert len(data["qualified"]) == 5
    assert all(study == "rank-fusion-sets" for study, _ in data["qualified"])
    full = data["30"]
    assert full["best_one_run"] == 2419
    counts = full["counts"]
    assert counts["best_by_trip"] == 2583
    assert counts["both_pass"] == 88
    assert counts["same_run_passes"] == 220
    assert counts["independent_passes"] == 225
    assert counts["union_passes"] == 244
    assert full["union_slots"]["median"] == 45
    assert counts["choices"] - counts["union_hits"] == 181
    assert counts["four_unrecovered"] == 5
