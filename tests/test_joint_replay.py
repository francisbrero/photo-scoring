"""Check opening and full-budget totals directly from the five frozen orders."""

import pytest

from evals.selection import joint_audit, joint_replay


def test_new_replay_reproduces_held_out_trip_results():
    keys = set(joint_audit.manifest())
    assert len(keys) == 12
    ranked = joint_replay.orders(keys)
    expected = {
        "Apple Vision": (5, 24, 47, 0),
        "SigLIP": (29, 62, 98, 7),
        "SigLIP + Qwen": (29, 61, 99, 7),
        "Scene coverage": (29, 61, 102, 8),
        "Five together": (30, 62, 102, 8),
    }
    assert expected.keys() == ranked.keys()
    edits = joint_audit.answers(keys)
    for method, rows in ranked.items():
        totals = [0, 0, 0, 0]
        for k, r in rows.items():
            keeper = edits[k]["primary"]
            for j, n in enumerate((5, 10, 30)):
                hits = len(set(r[:n]) & set(keeper[:n]))
                totals[j] += hits
            totals[3] += hits >= 9
        assert tuple(totals) == expected[method]
    results = joint_audit.frozen()
    assert results["passed_short_edit_checks"] and not results["met_recall_goal"]
    assert results["scores"]["Five together"]["same"]["total"]["hits"] == 100
    assert results["scores"]["Five together"]["shuffled"]["total"]["hits"] == 100


def test_replay_rejects_missing_controls_or_an_existing_folder(tmp_path):
    with pytest.raises(ValueError, match="same trips"):
        joint_replay.orders({"z084"})
    with pytest.raises(FileExistsError):
        joint_replay.write(tmp_path / "absent", tmp_path)
