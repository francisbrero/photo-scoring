"""Check joint and sequential decisions without loading models or photos."""

from itertools import combinations

import numpy as np
import pytest

from photo_score.triage import joint_opening


def _album(n):
    return (
        list(range(n)),
        np.zeros(n),
        np.zeros(n),
        np.eye(n),
        np.eye(n),
        np.eye(n, dtype="f"),
    )


def _brute(original, lead, follow, pooled, vision, topics):
    """Scalar enumeration and a fresh comparison with all earlier picks at each step."""
    pool = sorted(original[: min(30, 3 * len(original) // 10)])
    overlap, near, repeat, blocked, costs = {}, {}, {}, {}, {}

    def clip(x):
        return min(1.0, max(0.0, x))

    for i, j in combinations(pool, 2):
        v = vision[i] @ vision[j]
        mean = (v + pooled[i] @ pooled[j]) / 2
        t = float(np.float16(topics[i] @ topics[j]))
        for pair in ((i, j), (j, i)):
            blocked[pair] = max(v, mean) > 0.8 and not set(pair) <= set(original[:5])
            overlap[pair] = 0.8 * max(0, (mean - 0.7) / 0.3) ** 1.5
            overlap[pair] += 0.2 * clip((t - 0.6) / 0.4) ** 1.5
            near[pair] = 6 * clip((v - 0.86) / 0.1)
            repeat[pair] = 6 * clip(max(v - 0.86, mean - 0.85) / 0.075)
            costs[pair] = 0.25 * overlap[pair] ** (2 / 3) + near[pair] + repeat[pair]

    def utility(group):
        pairs = list(combinations(group, 2))
        if any(blocked[p] for p in pairs):
            return -np.inf
        return sum(lead[i] for i in group) - sum(costs[p] for p in pairs)

    best = max(combinations(pool, 5), key=utility)
    chosen = []

    def merit(i):
        earlier = [(j, i) for j in chosen]
        amount = sum(overlap[p] for p in earlier) ** (2 / 3)
        closest = max((near[p] for p in earlier), default=0)
        if len(chosen) >= 5:
            return follow[i] - 0.4 * amount - closest * (5 / (len(chosen) + 1)) ** 2
        score = lead[i] - 0.25 * amount - closest
        score -= max((repeat[p] for p in earlier), default=0)
        return score - 6 * any(blocked[p] for p in earlier)

    for _ in range(min(10, len(pool))):
        chosen.append(max((i for i in pool if i not in chosen), key=merit))
    sequence = chosen + [i for i in original if i not in chosen]
    return [i for i in sequence if i in best] + [i for i in sequence if i not in best]


@pytest.mark.parametrize("size", [20, 27, 34, 41])
def test_matches_brute_force_with_similar_photos(size):
    rng = np.random.default_rng(size)

    def unit(width, common):
        x = rng.normal(size=(size, width))
        x *= np.sqrt(1 - common) / np.linalg.norm(x, axis=1, keepdims=True)
        return np.column_stack((x, np.full(size, np.sqrt(common))))

    for _ in range(5):
        inputs = (
            rng.permutation(size).tolist(),
            rng.normal(size=size),
            rng.normal(size=size),
            unit(3, 0.68),
            unit(5, 0.71),
            unit(6, 0.65).astype("f"),
        )
        assert joint_opening.order(*inputs) == _brute(*inputs)


@pytest.mark.parametrize("n", [0, 1, 16, 19])
def test_fewer_than_six_candidates_stay_in_place(n):
    original, *inputs = _album(n)
    original.reverse()
    assert joint_opening.order(original, *inputs) == list(reversed(range(n)))


@pytest.mark.parametrize("n", [100, 150])
def test_equal_scores_across_batches_break_ties_by_digest_and_keep_the_rest(n):
    original, *inputs = _album(n)
    original.reverse()
    before = original.copy()
    result = joint_opening.order(original, *inputs)
    assert result[:10] == sorted(before[:30])[:10]
    assert result[10:] == [i for i in before if i not in result[:10]]
    assert set(result[:30]) == set(before[:30])
    assert original == before


@pytest.mark.parametrize(
    "visual,pooled,allowed", [(0.8, 0.8, True), (0.81, 0, False), (0.7, 0.92, False)]
)
def test_new_pairs_above_either_limit_are_forbidden_even_for_high_merit(
    visual, pooled, allowed
):
    inputs = _album(20)
    inputs[1][:6] = [20, 4, 3, 2, 1, 100]
    for vectors, similarity in ((inputs[3], pooled), (inputs[4], visual)):
        vectors[5, [0, 5]] = [similarity, np.sqrt(1 - similarity**2)]
    result = joint_opening.order(*inputs)
    assert result[:6] == ([5, 0, 1, 2, 3, 4] if allowed else [5, 1, 2, 3, 4, 0])


def test_identical_vectors_keep_the_original_five_as_the_only_allowed_set():
    original, lead, follow, *_ = _album(40)
    original.reverse()
    lead[original[5:12]] = 100
    same = np.ones((40, 1))
    result = joint_opening.order(original, lead, follow, same, same, same.astype("f"))
    assert set(result[:5]) == set(original[:5])
    assert sorted(result) == list(range(40))


@pytest.mark.parametrize("extra,first", [(0, [1, 2, 3, 6, 5]), (10, [5, 6, 1, 2, 3])])
def test_promotes_winners_in_sequential_order_even_from_beyond_ten(extra, first):
    inputs = _album(40)
    original, lead, follow, _, vision, _ = inputs
    original[5:7] = [6, 5]
    lead[:7] = [10 + extra, 7, 6, 5, 4, 9 + extra, 8.5 + extra]
    follow[7:12] = np.arange(7, 12)
    for i in (5, 6):
        vision[i, [0, i]] = [0.81, np.sqrt(1 - 0.81**2)]
    # Choosing 0 first makes both 5 and 6 less attractive by six points.
    # Both still win jointly, and with extra merit they also go early sequentially.
    result = joint_opening.order(*inputs)
    assert result[:5] == first
    assert result == _brute(*inputs)


def test_topic_similarity_uses_the_same_half_precision_as_coverage():
    inputs = _album(20)
    _, lead, _, _, _, topics = inputs
    topics[5, [0, 5]] = [0.7499, np.sqrt(1 - 0.7499**2)]
    lead[:4] = 1
    # Frame 5 would beat 4 before rounding the similarity up to 0.75.
    lead[5] = 0.25 * 0.2 ** (2 / 3) * (0.74995 - 0.6) / 0.4
    assert joint_opening.order(*inputs)[:5] == list(range(5))


@pytest.mark.parametrize("stop", [1, 3, 15])
def test_cancel_before_search_during_batches_or_during_ordering(monkeypatch, stop):
    monkeypatch.setattr(joint_opening, "_BATCH", 100)
    checks = iter(range(1, stop + 1))
    assert (
        joint_opening.order(*_album(40), cancelled=lambda: next(checks) == stop) == []
    )


def test_nonfinite_merit_cannot_silently_win():
    inputs = _album(20)
    inputs[1][0] = np.nan
    with pytest.raises(ValueError, match="opening"):
        joint_opening.order(*inputs)
