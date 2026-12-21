from itertools import permutations

import numpy as np
import pytest

from evals.selection.dominance import Limit, limit


def test_separate_targets_can_pass_when_one_shortlist_cannot():
    scores = np.eye(4)
    refs = np.array([[0, 1], [1, 2]])
    assert limit(scores, refs, 2, 2) == Limit(3, 2, 2, 3)
    assert limit(scores, refs, 1, 1) == Limit(2, 1, 1, 1)


def test_required_frames_share_prerequisites_and_include_prefix():
    signals = np.array([[3, 3], [1, 2], [2, 1], [0, 0]])
    targets = np.array([[1], [2]])
    assert limit(signals, targets, 2, 1) == Limit(1, 2, 2, 3)
    assert limit(signals, targets, 3, 1, (3,)) == Limit(1, 3, 3, 4)
    assert limit(signals, targets, 1, 1, (1,)) == Limit(1, 1, 3, 3)


def test_only_strict_agreement_forces_an_order():
    scores = np.array([[9.0, 1.0], [1.0, 1.0]])
    wanted = np.array([[1], [1]])
    assert limit(scores, wanted, 1, 1).matches == 2
    assert limit(scores[:, :1], wanted, 1, 1).matches == 0


def enumerate_valid_orders(scores, refs, cap, target, prefix):
    n = len(scores)
    free = set(range(n)) - set(prefix)
    rules = [(i, j) for i in free for j in free if np.all(scores[i] > scores[j])]
    best, one, two, joint = 0, n, n, n
    for tail in permutations(free):
        where = np.argsort(prefix + tail) + 1
        if not all(where[i] < where[j] for i, j in rules):
            continue
        slots = np.sort(where[refs], axis=1)
        best = max(best, int(np.sum(slots <= cap)))
        p, q = slots[:, target - 1]
        one = min(one, p)
        two = min(two, q)
        joint = min(joint, max(p, q))
    return Limit(best, one, two, joint)


def test_count_agrees_with_every_legal_permutation():
    rng = np.random.default_rng(998)
    for i in range(60):
        signals = rng.integers(0, 5, size=(6, 1 + i % 4))
        edits = np.stack([rng.permutation(6)[:3] for _ in range(2)])
        head = tuple(rng.permutation(6)[: i % 3])
        cap = int(rng.integers(len(head), 7))
        need = int(rng.integers(1, 4))
        params = signals, edits, cap, need, head
        assert limit(*params) == enumerate_valid_orders(*params)


def test_bad_inputs():
    with pytest.raises(ValueError):
        limit(np.eye(3), np.array([[0, 0], [1, 0]]), 2, 1)
    with pytest.raises(ValueError):
        limit(np.eye(3), np.array([[1], [0]]), 0, 1, (0,))
    with pytest.raises(ValueError):
        limit(np.eye(3), np.array([[1], [0]]), 1, 2)
    with pytest.raises(ValueError):
        limit(np.eye(3), np.array([[1], [3]]), 2, 1)
