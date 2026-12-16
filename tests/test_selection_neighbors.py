"""Check the frozen comparison using synthetic features and no Apple frameworks."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from evals.selection import neighbors


@pytest.fixture
def np():
    return pytest.importorskip("numpy", reason="Run with --extra curator.")


def test_one_neighbor_per_frame_and_stable_ties(np):
    # All images have identical features. The first other ID wins each tie.
    proximity = np.ones((3, 3))
    ratings = [0.2, 0.3, 0.1]
    result = neighbors.adjust([5, 5, 2], ratings, ratings[::-1], proximity)
    assert result == pytest.approx([2 / 3 - 0.4, 2 / 3 + 0.4, 1 / 6 - 0.4 / 3])
    assert np.all(proximity == 1)


def test_sparse_collections_and_unrelated_frames_keep_their_percentiles(np):
    values = [1, 2, 3]
    assert neighbors.adjust(values, values, values, np.eye(3)) == pytest.approx(
        [1 / 6, 1 / 2, 5 / 6]
    )
    pairs = np.ones((3, 3))
    pairs[2, :2] = pairs[:2, 2] = 0.82
    # The median is one. Half the adjustment applies to the isolated third photo.
    assert neighbors.adjust(values, values, values, pairs)[2] == pytest.approx(
        5 / 6 + 0.2
    )
    # Midway up the collection ramp, only half the vote counts.
    pairs = np.full((3, 3), 0.935)
    assert neighbors.adjust(values, values, values, pairs)[2] == pytest.approx(
        5 / 6 + 0.2
    )


def test_feature_vectors_are_normalized_and_checked(np):
    vectors = [np.array(x, dtype="<f4").tobytes() for x in ([4, 0], [1, 1], [0, 0])]
    matrix = neighbors.similarity(vectors[:2])
    assert np.allclose(matrix, [[1, 2**-0.5], [2**-0.5, 1]])
    with pytest.raises(ValueError, match="valid feature"):
        neighbors.similarity(vectors)
    with pytest.raises(ValueError, match="complete comparison"):
        neighbors.adjust([0, 1], [0, 1], [1], matrix)


@pytest.mark.parametrize("median,switched", [(0.91, False), (0.911, True), (1, True)])
def test_switch_only_defers_retakes_above_threshold(np, median, switched):
    ids = list("abcd")
    records = [SimpleNamespace(image_id=i) for i in reversed(ids)]
    descending = dict(zip(ids, [4, 3, 2, 1], strict=True))
    ascending = dict(zip(ids, [1, 2, 3, 4], strict=True))
    scores = {
        neighbors.REFERENCE: descending,
        "Curator": ascending,
        "Apple Vision": descending,
        "Technical quality": ascending,
        "Quick · Portfolio": descending,
    }
    with (
        patch.object(neighbors, "saved_scores", return_value=scores),
        patch.object(
            neighbors, "visual_similarity", return_value=np.full((4, 4), median)
        ),
        patch.object(neighbors, "visual_groups", return_value=[["a", "b"], ["d", "c"]]),
    ):
        original, _ = neighbors.orders(records, None)
        ranked, changed = neighbors.orders(records, None, adaptive=True)
    assert changed is switched
    assert len(original) == 6 and len(ranked) == 8
    assert all(ranked[name] == order for name, order in original.items())
    assert ranked[neighbors.REFERENCE] == ids
    assert ranked[neighbors.GROUPED] == list("dbca")
    assert ranked[neighbors.ADAPTIVE] == (list("dbca") if switched else ids)


@pytest.mark.parametrize("score", [False, True])
@pytest.mark.parametrize("adaptive", [False, True])
def test_order_commitment_does_not_consult_reference_ids(tmp_path, score, adaptive):
    (tmp_path / "eval.db").touch()
    tables = {"method": ["b", "a"]}
    with (
        patch.object(neighbors, "inputs", return_value={"photos": []}),
        patch.object(neighbors, "orders", return_value=(tables, adaptive)),
        patch.object(neighbors, "answers", side_effect=AssertionError),
        patch.object(neighbors, "rank_collections") as rank,
    ):
        result = neighbors.run(
            tmp_path, "neighbors", freeze=True, score=score, adaptive=adaptive
        )
    assert [c.args[2:] for c in rank.call_args_list] == (
        [("quick", "portfolio"), ("apple-curator", "keepers")] if score else []
    )
    data = {"orders": tables, "switched": True} if adaptive else tables
    assert result == {"photos": neighbors.commitment(data)}
