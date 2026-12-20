from collections import Counter

import numpy as np
import pytest

from evals.selection import stories


def test_sampling_is_blind_stable_and_balanced():
    similarities = np.zeros((10, 100, 100))
    pairs = stories.sample("u001", similarities)
    assert stories.sample("u001", similarities) == pairs
    assert stories.sample("u002", similarities) != pairs
    assert len({frozenset(p[:2]) for p in pairs}) == 20
    counts = Counter(index for p in pairs for index in p[:2])
    assert max(counts.values()) == 2
    assert min(counts) >= 1 and max(counts) <= 100
    assert Counter(p.stratum for p in pairs) == {
        "visual": 8,
        "subject": 6,
        "disagreement": 3,
        "random": 3,
    }


def test_visual_subject_disagreement_and_unused_style():
    similarities = np.zeros((10, 100, 100))
    similarities[:6, 0, 1] = 1
    similarities[[6, 7, 9], 2, 3] = 1
    similarities[0, 4, 5] = 1
    similarities[1, 4, 5] = -1
    similarities += similarities.transpose(0, 2, 1).copy()
    pairs = stories.sample("u101", similarities)
    strata = {tuple(sorted(p[:2])): p.stratum for p in pairs}
    assert strata[1, 2] == "visual"
    assert strata[3, 4] == "subject"
    assert strata[5, 6] == "disagreement"
    similarities[8, 0, 4] = similarities[8, 4, 0] = 1
    assert stories.sample("u101", similarities) == pairs
    assert stories._ranks([2, 4, 4, 2, 2, 8]).tolist() == [2, 4.5, 4.5, 2, 2, 6]


def test_incomplete_or_asymmetric_similarities_are_rejected():
    with pytest.raises(ValueError):
        stories.sample("bad", np.zeros((1, 100, 100)))
    a = np.ones((10, 100, 100))
    a[0, 4, 9] = 0
    with pytest.raises(ValueError):
        stories.sample("bad", a)
    a[0, 4, 9] = np.nan
    with pytest.raises(ValueError):
        stories.sample("bad", a)


def test_agreement_corrects_swapped_sides_and_excludes_ties():
    assert stories.agreement(
        ["0L", "1R", "2T", "1R", "0L"], ["0R", "2R", "2T", "0T", "1R"]
    ) == {
        "pairs": 5,
        "first_flags": 3,
        "second_flags": 3,
        "shared_flags": 2,
        "same_repetition": 3,
        "same_grade": 2,
        "same_choice": 3,
        "two_decisions": 3,
        "same_decision": 2,
    }
    for bad in ([], ["1L", "1R"], ["3R"], ["1A"], [""]):
        with pytest.raises(ValueError):
            stories.agreement(["1L"], bad)


def test_published_story_votes_reproduce_the_two_batches():
    from pathlib import Path
    import json

    rows = json.loads(Path(stories.__file__).with_name("story-votes.json").read_text())
    result = stories.summarize(rows)
    pilot = result["pilot"]
    assert pilot["pairs"] == 480
    assert (pilot["same_repetition"], pilot["same_grade"], pilot["same_decision"]) == (
        450,
        414,
        380,
    )
    later = result["additional"]
    assert (later["pairs"], later["same_repetition"], later["shared_flags"]) == (
        5280,
        4976,
        3406,
    )
    assert (later["two_decisions"], later["same_decision"]) == (5269, 4355)
    assert result["all"]["shared_flags"] == 3708
    for field in result["all"]:
        assert result["all"][field] == pilot[field] + later[field]
        assert result["all"][field] == sum(
            result[r][field] for r in ["visual", "subject", "disagreement", "random"]
        )
    with pytest.raises(ValueError):
        stories.summarize({"u001": rows["u001"]})
    rows["v192"][0][3] = rows["v192"][1][3]
    with pytest.raises(ValueError):
        stories.summarize(rows)
