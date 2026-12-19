"""Verify the offline feedback protocol without models or real photographs."""

from unittest.mock import patch

import pytest

from evals.selection import feedback


@pytest.fixture
def np():
    return pytest.importorskip("numpy", reason="Run with --extra curator.")


def test_one_decision_per_slot_and_no_questions_about_future_photos(np):
    policy = feedback.Review(
        np.array([[0.90, 0.80, 0.20], [0.60, 0.10, 0.70]]), np.log([0.5, 0.5])
    )
    for answer, expected in ((True, [0, 1]), (False, [0, 2])):
        seen = []

        def decide(index):
            assert index not in seen
            seen.append(index)
            return answer

        assert policy.select(0, decide) == []
        assert policy.select(2, decide) == seen == expected
        assert policy.fixed()[0] == 0
    with pytest.raises(ValueError):
        policy.select(4, lambda _: False)


def test_rates_and_priors_do_not_read_keeper_count(np):
    policy = feedback.Review.from_scores(np.array([[0, 0, 0], [-1, 1, 0], [1, -1, 0]]))
    rates = np.tile([0.03, 0.1, 0.2], 3)
    np.testing.assert_allclose(policy.probabilities.mean(axis=1), rates, atol=1e-5)
    np.testing.assert_allclose(
        np.exp(policy.log_weights).reshape(3, 3).sum(1), [0.25, 0.375, 0.375]
    )
    for bad in (np.ones((1, 4)), np.ones((3, 0)), np.full((2, 4), np.nan)):
        with pytest.raises(ValueError):
            feedback.Review.from_scores(bad)


def test_shuffle_replays_spend_only_the_initial_slots_and_preserve_ties(np):
    ids = list("abcdefghij")
    calls = []

    def result():
        return feedback.measure(
            ids, np.ones((3, 10)), ["b", "j"], np.random.default_rng(42), 4
        )

    original = feedback.Review.select

    def trace(self, slots, reveal):
        calls.append(slots)
        return original(self, slots, reveal)

    with patch.object(feedback.Review, "select", trace):
        stats = result()
    assert calls == [3, 10, 3, 3, 3, 3]
    assert stats["slots"] == 3 and stats["keepers"] == 2
    assert stats["shuffled"] == [1, 1, 1, 1]
    assert stats["blend"] == stats["fixed"] == stats["feedback"] == [1, 10, False]
    assert stats["by_cutoff"] == {
        "5": {"slots": 0, "blend": 0, "fixed": 0, "feedback": 0},
        "10": {"slots": 1, "blend": 0, "fixed": 0, "feedback": 0},
        "20": {"slots": 2, "blend": 1, "fixed": 1, "feedback": 1},
        "30": {"slots": 3, "blend": 1, "fixed": 1, "feedback": 1},
    }
    assert result() == stats


def test_freeze_is_content_ordered_and_does_not_read_reference(np, tmp_path):
    from types import SimpleNamespace

    photos = [SimpleNamespace(image_id=key) for key in ("b", "a")]
    data = {"album": photos}
    with (
        patch.object(feedback, "inputs", return_value=data),
        patch.object(feedback, "features", return_value=np.ones((2, 2))) as columns,
        patch.object(feedback, "answers", side_effect=AssertionError),
    ):

        def freeze():
            return feedback.run(
                tmp_path, "shoots", np.ones(1), score=False, freeze=True
            )

        first = freeze()
        photos.reverse()
        assert first == freeze()
        columns.return_value[0, 1] = 2
        assert first != freeze()
