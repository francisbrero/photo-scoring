"""Audit development comparisons without inference, model files or photos."""

import json

import pytest

from evals.selection import context_audit as audit


def test_replacements_reference_original_ranks():
    order = list(range(100, 0, -1))
    assert audit.apply(order, []) == order[15:30]
    assert audit.apply(order, [16, 30, 31, 100]) == order[16:29] + [70, 1]


@pytest.mark.parametrize(
    "changed",
    [[15, 31], [16, 30], [31, 32], [16, 31, 31, 17], [16, 31.0], [16, 101], None],
)
def test_bad_changes_cannot_expand_or_reorder_the_opening(changed):
    with pytest.raises(ValueError, match="requires one"):
        audit.apply(list(range(1, 101)), changed)


@pytest.mark.parametrize("problem", ["variant", "trip"])
def test_only_expected_comparisons(tmp_path, problem):
    data = json.loads(audit.CHANGES.read_text(encoding="utf-8"))
    if problem == "variant":
        del data["fg"]
    else:
        data["fg"]["extra"] = [16, 31]
    file = tmp_path / "changes.json"
    file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="comparisons|Unknown trip"):
        audit.audit(file)


def test_paired_results_for_both_original_edits():
    runs = audit.audit()
    for row in runs.values():
        assert row["trips"] == 142
        assert row["app"] == dict(primary=1172, repeat=1179, edits=136, both=43)
        delta = row["gained"] - row["lost"]
        assert sum(row["fold_changes"]) == delta
        assert row["completed"]["primary"] + row["completed"]["repeat"] == 2351 + delta
    joint = runs["joint"]
    assert joint["fold_changes"] == [11, 13, 1, 1, 12]
    assert joint["completed"] == dict(primary=1192, repeat=1197, edits=145, both=45)
    assert (joint["slots"], joint["gained"], joint["lost"]) == (411, 85, 47)
    assert joint["difference_pp"] == 1.34
    assert joint["interval_pp"] == [0.39, 2.29]

    last = runs["last"]
    assert last["completed"] == dict(primary=1177, repeat=1184, edits=139, both=42)
    assert (last["slots"], last["gained"], last["lost"]) == (452, 92, 82)
    assert last["interval_pp"] == [-0.7, 1.41]

    extended = runs["extended_low"]
    assert extended["completed"] == dict(primary=1196, repeat=1195, edits=141, both=42)
    assert (extended["slots"], extended["gained"], extended["lost"]) == (444, 100, 60)
    assert extended["fold_changes"] == [13, 19, -4, 3, 9]
    assert extended["interval_pp"] == [0.39, 2.43]

    condition = runs["condition"]
    assert condition["completed"] == dict(primary=1188, repeat=1185, edits=145, both=47)
    assert (condition["slots"], condition["gained"], condition["lost"]) == (410, 97, 75)
    assert condition["fold_changes"] == [5, 10, -6, 2, 11]

    combined = runs["combined"]
    assert combined["completed"] == dict(primary=1197, repeat=1196, edits=147, both=46)
    assert (combined["slots"], combined["gained"], combined["lost"]) == (390, 87, 45)
    assert combined["fold_changes"] == [14, 18, 4, 1, 5]
    assert combined["interval_pp"] == [0.56, 2.39]

    scene = runs["coverage"]
    assert scene["completed"] == dict(primary=1216, repeat=1194, edits=155, both=53)
    assert (scene["slots"], scene["gained"], scene["lost"]) == (570, 134, 75)
    assert scene["fold_changes"] == [15, 16, 6, 6, 16]
    assert scene["difference_pp"] == 2.08
    assert scene["interval_pp"] == [0.95, 3.17]
