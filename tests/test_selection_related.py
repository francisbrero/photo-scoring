"""Verify the scene feedback experiment on small synthetic collections."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from evals.selection import related


@pytest.fixture
def np():
    return pytest.importorskip("numpy", reason="Run with --extra curator.")


def test_decisions_cost_one_slot_and_can_change_the_next_scene(np):
    scores = np.tile(np.arange(6, 0, -1) - 3.5, (2, 1))
    scenes = np.eye(3)[[0, 1, 2, 0, 1, 0]]
    policy = related.RelatedReview.from_features(scores, scenes)
    calls = []

    def decide(index):
        assert len(calls) < 3 and index not in calls
        calls.append(index)
        return index == 0

    assert policy.select(0, decide) == []
    assert policy.select(3, decide) == calls == [0, 1, 3]
    assert policy.select(3, lambda _: False) == [0, 1, 2]
    full = policy.select(6, lambda i: i in (0, 4))
    assert full[:3] == calls
    assert sorted(full) == list(range(6))
    for slots in (-1, 7):
        with pytest.raises(ValueError):
            policy.select(slots, decide)


def test_unrelated_frames_reproduce_global_policy_and_shuffles(np):
    scores = np.random.default_rng(42).normal(size=(4, 20))
    ids = list("abcdefghijklmnopqrst")
    targets = ["a", "g", "s"]
    baseline = related.feedback.measure(
        ids, scores, targets, np.random.default_rng(2), 8
    )
    result = related.measure(
        ids, scores, np.eye(20), targets, np.random.default_rng(2), 8
    )
    assert result["shuffled"] == baseline["shuffled"]
    assert result["related"] == baseline["feedback"]
    for cutoff, row in result["by_cutoff"].items():
        assert row["related"] == baseline["by_cutoff"][cutoff]["feedback"]


def test_bad_or_missing_scene_vectors_fail_before_replay(np, tmp_path):
    for vectors in [np.eye(3), np.zeros((2, 2)), np.full((2, 3), np.nan)]:
        with pytest.raises(ValueError, match="normalized"):
            related.RelatedReview.from_features(np.ones((4, 2)), vectors)
    batch = {"album": [SimpleNamespace(image_id=key) for key in ("b", "a")]}
    with (
        patch.object(related, "inputs", return_value=batch),
        patch.object(related.feedback, "features", return_value=np.ones((4, 2))),
        patch.object(related, "saved_scene", return_value=None) as saved,
        patch.object(related, "answers", side_effect=AssertionError),
    ):

        def run(freeze):
            return related.run(tmp_path, "dense", np.eye(2), score=False, freeze=freeze)

        with pytest.raises(ValueError, match="Missing scene data"):
            run(True)
        vectors = {"a": (1, 0), "b": (0, 1)}
        saved.side_effect = lambda key, _: SimpleNamespace(vector=lambda: vectors[key])
        first = run(True)
        batch["album"].reverse()
        assert first == run(True)
        vectors["a"] = (-1, 0)
        assert first != run(True)
        with pytest.raises(ValueError, match="frozen study"):
            run(False)
