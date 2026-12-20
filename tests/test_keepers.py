"""Verify exact keeper recall without photos, network access or model weights."""

import pytest

from evals.triage.keepers import saved_reports, table
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.summary import folder_matches


def test_strongest_picks_use_the_declared_subset_and_the_displayed_order():
    ids = list("abcdefghijklmnopqrst")
    keepers = list("bfkt")
    opening = list("fb")
    report = evaluate_keepers(ids, keepers, ids[:-1], strongest_ids=opening)
    assert report.hits == 2 and report.reviewed == 6 and report.same_size_hits == 1
    assert report.strongest.model_dump() == {
        "count": 2,
        "same_size_hits": 1,
        "in_shortlist": 2,
    }
    one = evaluate_keepers(ids, keepers, ids[:1], strongest_ids=opening)
    assert one.strongest.same_size_hits is None and not one.strongest.in_shortlist
    swapped = evaluate_keepers(
        ids,
        keepers,
        list("bfacde") + ids[6:],
        reviewed=1,
        before_grouping=ids,
        strongest_ids=opening,
    )
    assert swapped.strongest.same_size_hits == 2 and swapped.strongest.in_shortlist == 1
    plain = evaluate_keepers(ids, keepers, ids)
    assert plain.strongest is None
    assert "strongest" not in folder_matches([report, plain])
    assert "Top 2" not in folder_matches([report, one])
    assert "Strongest picks in initial shortlist  2/4" in folder_matches([report, one])
    for wrong in (["k", "k"], ["a"], ["missing"]):
        with pytest.raises(ValueError):
            evaluate_keepers(ids, keepers, ids, strongest_ids=wrong)


def test_grouping_counts_crossings_at_the_actual_cutoff_even_when_recall_ties():
    ids = list("abcdefghijklmnopqrst")
    keepers = list("bdght")
    grouped = list("acfghbdeijklmnopqrs")
    report = evaluate_keepers(
        ids, keepers, grouped, reviewed=5, before_grouping=ids[:-1]
    )
    assert report.hits == 2 and report.reviewed == 5 and report.budget == 6
    assert report.unscored_ids == ["t"]
    assert report.grouping.model_dump() == {
        "replaced": 3,
        "gained": {"g": 7, "h": 8},
        "lost": {"b": 2, "d": 4},
    }
    assert report.keeper_ranks["b"] == 6 and report.keeper_ranks["h"] == 5
    assert evaluate_keepers(ids, keepers, grouped).grouping is None
    same = evaluate_keepers(ids, keepers, grouped, reviewed=8, before_grouping=ids[:-1])
    assert same.grouping.replaced == 0
    assert not same.grouping.gained and not same.grouping.lost
    with pytest.raises(ValueError, match="preserve"):
        evaluate_keepers(ids, keepers, grouped, before_grouping=ids)


def test_equal_size_agreement_depends_on_order_not_review_size():
    ids = list("abcdefghijklmnopqrst")
    keepers = [ids[i] for i in (0, 3, 7)]
    short = evaluate_keepers(ids, keepers, ids, reviewed=1)
    long = evaluate_keepers(ids, keepers, ids, reviewed=8)
    assert short.same_size_hits == long.same_size_hits == 1
    assert short.hits == 1 and long.hits == 3
    assert evaluate_keepers(ids, keepers, ids[:2]).same_size_hits is None


def test_exact_goal_boundary_and_cost_of_an_extra_frame():
    inputs = [str(i) for i in range(190)]
    keepers = inputs[:50]
    ranked = inputs[:44] + inputs[50:62] + inputs[44:50] + inputs[62:]
    exact = evaluate_keepers(inputs, keepers, ranked)
    assert exact.passed and exact.feasible
    assert exact.hits == exact.needed_hits == 45
    assert exact.same_size_hits == 44
    assert exact.reviewed == exact.budget == exact.min_review_for_90 == 57
    assert exact.misses == 5 and exact.missed_ids == keepers[45:]
    assert exact.keeper_ranks[keepers[44]] == 57
    assert exact.keeper_ranks[keepers[45]] == 58
    assert exact.review_fraction == 0.3 and exact.recall == 0.9
    assert exact.precision == 45 / 57

    fewer = evaluate_keepers(inputs, keepers, ranked, reviewed=56)
    more = evaluate_keepers(inputs, keepers, ranked, reviewed=58)
    assert fewer.hits == 44 and not fewer.passed
    assert more.hits == 46 and not more.passed
    assert fewer.keeper_count == more.keeper_count == 50
    assert fewer.min_review_for_90 == more.min_review_for_90 == 57


def test_missed_keepers_follow_rank_then_unscored_originals():
    report = evaluate_keepers(list("abcdef"), list("fcea"), list("adbec"))
    assert report.keeper_ranks == {"a": 1, "e": 4, "c": 5, "f": None}
    assert report.missed_ids == list("ecf")
    assert report.hits == 1 and report.unscored == 1


def test_undecodable_keeper_is_a_miss_and_a_similar_frame_gets_no_credit():
    inputs = ["burst-1", "burst-2", "blurred", "other", "broken", "last", "later"]
    result = evaluate_keepers(inputs, ["burst-2", "broken"], ["burst-1", "burst-2"])
    assert result.total_input == 7 and result.reviewed == result.budget == 2
    assert result.unscored == 5 and result.unscored_ids == inputs[2:]
    assert result.hits == 1 and result.recall == result.precision == 0.5
    assert result.missed_ids == ["broken"] and result.min_review_for_90 is None
    assert result.feasible and not result.passed
    early = evaluate_keepers(inputs, ["burst-2"], ["burst-1"])
    assert early.hits == 0 and early.review_fraction == 1 / 7
    assert early.reviewed == 1 and early.budget == 2


def test_tiny_collections_cannot_pass_by_rounding_up():
    photos = ["a", "b", "c"]
    strict = evaluate_keepers(photos, ["a"], photos)
    assert strict.reviewed == strict.budget == 0 and strict.precision is None
    assert strict.recall == 0 and not strict.feasible
    first = evaluate_keepers(photos, ["a"], photos, reviewed=1)
    assert first.recall == 1 and first.min_review_for_90 == 1 and not first.passed
    assert "infeasible" in table({"Tiny": [first]})


def test_no_positives_and_no_scores_have_distinct_meanings():
    inputs = ["a", "b", "c", "d"]
    empty = evaluate_keepers(inputs, [], inputs)
    assert empty.keeper_count == 0 and empty.reviewed == 1
    assert empty.precision is empty.recall is empty.min_review_for_90 is None
    assert empty.same_size_hits is None
    assert empty.feasible is empty.passed is None
    assert "unmeasured" in table({"Empty": [empty]})

    failed = evaluate_keepers(inputs, ["a"], [])
    assert failed.recall == 0 and failed.reviewed == 0
    assert failed.unscored == 4 and failed.misses == 1
    assert failed.min_review_for_90 is None and failed.passed is False


@pytest.mark.parametrize(
    ("inputs", "keepers", "ranked"),
    [
        ([], [], []),
        (["a", "a"], [], []),
        (["a"], ["a", "a"], []),
        (["a"], ["a"], ["a", "a"]),
        (["a"], ["unknown"], ["a"]),
        (["a"], ["a"], ["unknown"]),
        ([" "], [], []),
        (["a"], [None], []),
        (["a"], [], "a"),
    ],
)
def test_invalid_or_duplicate_ids_fail_instead_of_changing_the_budget(
    inputs, keepers, ranked
):
    with pytest.raises(ValueError):
        evaluate_keepers(inputs, keepers, ranked)


@pytest.mark.parametrize("count", [-1, 2, 0.5, True])
def test_review_count_must_match_an_actual_prefix(count):
    with pytest.raises(ValueError, match="Reviewed"):
        evaluate_keepers(["a", "b"], ["b"], ["a"], reviewed=count)


def test_saved_portfolio_reproduces_the_fixed_reference_curve():
    reports = saved_reports()
    assert [r.hits for r in reports["Estimates"]] == [4, 5, 7, 7, 9, 11]
    assert [r.hits for r in reports["Local AI"]] == [4, 5, 7, 7, 11, 11]
    assert [r.hits for r in reports["Qwen aesthetics"]] == [2, 5, 7, 8, 11, 12]
    assert [r.hits for r in reports["Curator"]] == [3, 5, 7, 11, 12, 12]
    for method, rows in reports.items():
        assert {r.keeper_count for r in rows} == {12}
        assert {r.needed_hits for r in rows} == {11}
        assert {r.min_review_for_90 for r in rows} == {
            {"Estimates": 48, "Curator": 28}.get(method, 40)
        }
        assert rows[2].recall == 7 / 12 and rows[2].reviewed == 18
        assert all(r.passed is False for r in rows)
    assert table(reports).count("58.3% | 38.9%") == 4


def test_stress_budgets_exclude_generated_copies_and_always_round_down():
    reports = saved_reports(split="stress", keepers=25, review=[0, 30, 100])
    for empty, budget, full in reports.values():
        assert budget.total_input == 24 and budget.reviewed == 7
        assert empty.precision is None and empty.hits == 0
        assert full.keeper_count == full.hits == 6 and not full.passed


def test_public_command_rejects_invalid_percentages():
    with pytest.raises(ValueError, match="keeper"):
        saved_reports(keepers=0)
    with pytest.raises(ValueError, match="review"):
        saved_reports(review=[30, 101])
