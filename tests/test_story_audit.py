from pathlib import Path
import json

import pytest

from evals.selection import story_audit


def answers():
    return json.loads(
        Path(story_audit.__file__).with_name("story-check.json").read_text()
    )


def test_each_measured_pair_is_used_once():
    result = story_audit.compare(answers())
    assert result["agreement"]["pairs"] == 1954
    for name in story_audit.methods():
        row = result[name]
        assert row["mean"] == sum(row["trips"]) / 2
        for subs, trips, pairs in zip(
            row["substitutes"], row["trips"], row["pairs"], strict=True
        ):
            assert 0 <= subs <= trips <= 142
            assert row["shared"] <= trips <= pairs <= 1420
    assert (
        result["penalty vs released"]["change"]
        == result["penalty"]["mean"] - result["released"]["mean"]
    )


def test_missing_repeated_or_unused_answers_are_rejected():
    rows = answers()
    key = next(iter(rows))
    row = rows[key].pop()
    with pytest.raises(ValueError, match="Incomplete"):
        story_audit.compare(rows)
    rows[key].extend([row, row])
    with pytest.raises(ValueError, match="uplicate"):
        story_audit.compare(rows)
    rows[key].pop()
    used = {tuple(r[:2]) for r in rows[key]}
    num = next(k for k in range(2, 101) if (1, k) not in used)
    rows[key].append([1, num, "0L", "0R"])
    with pytest.raises(ValueError, match="Unexpected"):
        story_audit.compare(rows)


def test_reference_check_reuses_all_shared_grades():
    extra = json.loads(
        Path(story_audit.__file__).with_name("story-references.json").read_text()
    )
    current = answers()
    combined = story_audit.compare(current, extra)
    base = story_audit.compare(current)
    assert combined["agreement"]["pairs"] == 3788
    for name in story_audit.methods():
        for key, value in base[name].items():
            assert combined[name][key] == value
    for name in ("primary", "repeat"):
        assert combined[name]["shared_pairs"] == combined[name]["in_either_edit"]
    assert combined["primary"]["in_both_edits"] == combined["repeat"]["in_both_edits"]
    key = next(iter(current))
    extra[key].append(current[key][0])
    with pytest.raises(ValueError, match="uplicate"):
        story_audit.compare(current, extra)
