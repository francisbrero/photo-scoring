"""Independently enumerate every ordering boundary on small lists."""

from fractions import Fraction
from itertools import combinations, permutations

import numpy as np
import pytest

from evals.selection import weight_range as wr


def verify(pieces, points, expected):
    covered = [(area.lo, area.hi, area.left, area.right) for area, _ in pieces]
    assert covered[0][0] == 0 and covered[0][2]
    assert covered[-1][1] == 1 and covered[-1][3]
    for a, b in zip(covered, covered[1:]):
        assert a[1] == b[0] and a[3] != b[2]
    edges = sorted({*points, *[a[0] for a in covered], *[a[1] for a in covered]})
    for t in [*edges, *[(s + t) / 2 for s, t in zip(edges, edges[1:])]]:
        assert [x for area, x in pieces if area.contains(t)] == [expected(t)]


def crossings(a, b):
    for i, j in combinations(range(len(a)), 2):
        if b[i] != b[j]:
            t = Fraction(int(a[i]) - int(a[j]), int(b[j]) - int(b[i]))
            if 0 <= t <= 1:
                yield t


def test_isolated_winner_at_triple_tie_and_at_endpoints():
    result = wr.winners([1, 2, 0], [0, -2, 2], [2, 1, 0], wr.Span())
    h = Fraction(1, 2)
    assert result == [
        (wr.Span(0, h, True, False), 1),
        (wr.Span(h, h), 0),
        (wr.Span(h, 1, False, True), 2),
    ]
    result = wr.winners([1, 0, 1], [0, 2, 1], [2, 0, 1], wr.Span())
    assert result == [
        (wr.Span(0, 0), 0),
        (wr.Span(0, 1, False, False), 2),
        (wr.Span(1, 1), 1),
    ]
    assert wr.winners([1, 0, 1], [0, 2, 1], [0, 1, 2], wr.Span(0, 1, False, False)) == [
        (wr.Span(0, 1, False, False), 2)
    ]


def test_exact_nearly_coincident_intersections():
    n = 2**56
    a = [n, 0, -n - 1]
    b = [-2 * n - 1, 0, 2 * n + 3]
    pieces = wr.winners(a, b, [0, 1, 2], wr.Span())
    assert [k for _, k in pieces] == [0, 1, 2]
    mid = pieces[1][0]
    assert mid.lo < mid.hi and float(mid.lo) == float(mid.hi)


def test_all_pair_crossings_agree_with_exact_maximum():
    rng = np.random.default_rng(16)
    for _ in range(50):
        a, b = [row.tolist() for row in rng.integers(-4, 5, size=(2, 11))]
        pieces = wr.winners(a, b, list(range(len(a))), wr.Span())
        verify(
            pieces,
            crossings(a, b),
            lambda t: max(range(len(a)), key=lambda i: a[i] + b[i] * t),
        )


@pytest.mark.parametrize("vary", [False, True])
def test_sequential_envelope_against_every_possible_prefix(vary):
    rng = np.random.default_rng(104)
    n = 6
    quanta = 100
    a, b = rng.integers(-50, 50, size=(2, n))
    costs = rng.random((n, n))
    vision = 0.82 + 0.17 * rng.random((n, n))

    def lines(prefix):
        p = 0.25 * costs[list(prefix)].sum(axis=0) ** (2 / 3)
        p += (
            6
            * (0.05 * n / (len(prefix) + 1)) ** 2
            * np.clip((vision[list(prefix)].max(0) - 0.86) / 0.10, 0.0, 1.0)
        )
        charge = np.rint(p * quanta).astype(int)
        return (a, -a - charge) if vary else (a - charge, b)

    knots = set()
    for k in range(3):
        for history in permutations(range(1, n), k):
            knots.update(crossings(*lines((0, *history))))

    def direct(t):
        result = (0,)
        while len(result) < 4:
            c, d = lines(result)
            other = [i for i in range(n) if i not in result]
            result += (max(other, key=lambda i: int(c[i]) + int(d[i]) * t),)
        return result

    paths = list(
        wr.paths(
            a / quanta, b / quanta, costs, vision, [0], 4, vary_cost=vary, units=quanta
        )
    )
    verify(paths, knots, direct)


def test_invalid_or_empty_intervals():
    with pytest.raises(ValueError):
        wr.Span(0, 0, False, True)
    with pytest.raises(ValueError):
        wr.winners([0], [1], [], wr.Span())
    with pytest.raises(ValueError):
        wr.winners([0, 2], [0], [0], wr.Span())
    with pytest.raises(ValueError):
        list(wr.paths(np.ones(4), np.zeros(4), np.eye(4), np.eye(4), [0, 0], 3))


def test_best_shared_weight_can_be_a_single_point_or_an_open_interval():
    p = Fraction(1, 3)
    q = Fraction(2, 3)
    # First metric peaks at p. The second requires p < t < q.
    trips = [
        [(wr.Span(0, p), (4, 0)), (wr.Span(p, 1, False, True), (1, 3))],
        [
            (wr.Span(0, p, True, False), (1, 0)),
            (wr.Span(p, q, True, False), (3, 4)),
            (wr.Span(q, 1), (0, 1)),
        ],
    ]
    first, second = wr.shared_maxima(trips)
    assert first == wr.Maximum(p, (7, 4))
    assert second == wr.Maximum(Fraction(1, 2), (4, 7))
    with pytest.raises(ValueError):
        wr.shared_maxima([[(wr.Span(0, p), (1,)), (wr.Span(p, 1), (1,))]])
    with pytest.raises(ValueError):
        wr.shared_maxima([[(wr.Span(0, p), (1,))]])
    with pytest.raises(ValueError):
        wr.shared_maxima(
            [[(wr.Span(0, p), (1,)), (wr.Span(p, 1, False, True), (1, 2))]]
        )
    with pytest.raises(ValueError):
        wr.shared_maxima([])


def test_same_weight_is_shared_when_two_trips_have_opposite_optima():
    h = Fraction(1, 2)
    a = wr.Span(0, h)
    b = wr.Span(h, 1, False, True)
    result = wr.shared_maxima([[(a, (10,)), (b, (7,))], [(a, (8,)), (b, (10,))]])
    assert result == [wr.Maximum(Fraction(0), (18,))]


def test_empty_opening_starts_with_no_penalty_and_handles_pure_cost_tie():
    score = np.array([0.5, 2.0, 1.0])
    zeros = np.zeros(3)
    result = list(wr.paths(score, zeros, np.eye(3), np.eye(3), [], 2, vary_cost=True))
    assert result == [(wr.Span(0, 1, True, False), (1, 2)), (wr.Span(1, 1), (0, 1))]
    with pytest.raises(ValueError):
        list(wr.paths(score, zeros, np.eye(3), np.eye(3), [], 0))
