"""Exact weight intervals for a sequential shortlist. See WEIGHT-RANGE.md."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from fractions import Fraction

import numpy as np


@dataclass(frozen=True)
class Span:
    lo: Fraction = Fraction(0)
    hi: Fraction = Fraction(1)
    left: bool = True
    right: bool = True

    def __post_init__(self):
        if not (0 <= self.lo <= self.hi <= 1) or (
            self.lo == self.hi and not (self.left and self.right)
        ):
            raise ValueError("Expected a nonempty interval inside [0, 1].")

    def contains(self, point: Fraction) -> bool:
        return (self.lo < point or (self.left and self.lo == point)) and (
            self.hi > point or (self.right and self.hi == point)
        )


def winners(
    intercept: Sequence[int], slope: Sequence[int], options: Sequence[int], span: Span
) -> list[tuple[Span, int]]:
    """Partition a weight interval by the first maximum of affine functions.

    At an intersection a third candidate can win at that exact point. Track
    the two one-sided limits independently from the digest-order tie break.
    """
    if len(intercept) != len(slope) or not len(options):
        raise ValueError("Expected aligned lines and at least one candidate.")
    # Python integers keep cross-products exact even on very narrow intervals.
    a, b = list(map(int, intercept)), list(map(int, slope))
    active = sorted(map(int, options))
    if active[0] < 0 or active[-1] >= len(a) or len(set(active)) != len(active):
        raise ValueError("Expected distinct valid candidates.")

    def at(t: Fraction) -> tuple[int, int, int]:
        n, d = t.numerator, t.denominator
        pivot = before = after = active[0]
        top = a[pivot] * d + b[pivot] * n
        for i in active[1:]:
            value = a[i] * d + b[i] * n
            if value > top:
                pivot = before = after = i
                top = value
            elif value == top:
                if b[i] < b[before]:
                    before = i
                if b[i] > b[after]:
                    after = i
        return before, pivot, after

    pieces = []

    def emit(area: Span, choice: int) -> None:
        if pieces and pieces[-1][1] == choice:
            previous = pieces.pop()[0]
            area = Span(previous.lo, area.hi, previous.left, area.right)
        pieces.append((area, choice))

    def visit(area: Span, low: int, high: int) -> None:
        if low == high:
            # No other line can rise above this one between two winning ends.
            emit(area, low)
            return
        cross = Fraction(a[low] - a[high], b[high] - b[low])
        if not area.contains(cross):
            raise ArithmeticError("Endpoint winners intersect outside their domain.")
        left, point, right = at(cross)
        if area.lo < cross:
            visit(Span(area.lo, cross, area.left, False), low, left)
        emit(Span(cross, cross), point)
        if cross < area.hi:
            visit(Span(cross, area.hi, False, area.right), right, high)

    visit(span, at(span.lo)[1 if span.left else 2], at(span.hi)[1 if span.right else 0])
    return pieces


def paths(
    score: np.ndarray,
    change: np.ndarray,
    costs: np.ndarray,
    vision: np.ndarray,
    prefix: Sequence[int],
    limit: int,
    *,
    vary_cost: bool = False,
    units: int = 100_000_000,
) -> Iterator[tuple[Span, tuple[int, ...]]]:
    """Append choices, updating both penalties on each interval independently.

    With vary_cost, favor score at zero and minimize the penalty at one.
    Otherwise the unpenalized estimate is score + t * change.
    """
    n = len(score)
    start = tuple(map(int, prefix))
    if (
        score.shape != (n,)
        or change.shape != (n,)
        or costs.shape != (n, n)
        or vision.shape != (n, n)
        or not all(np.isfinite(v).all() for v in (score, change, costs, vision))
        or np.any(costs < 0)
        or not 0 < limit <= n
        or len(start) > limit
        or len(set(start)) != len(start)
        or any(i < 0 or i >= n for i in start)
        or units <= 0
    ):
        raise ValueError("Invalid ranking inputs, prefix or limit.")
    original = np.rint(score * units).astype(np.int64)
    slope = np.rint(change * units).astype(np.int64)

    def visit(span, indices, covered, near):
        if len(indices) == limit:
            yield span, indices
            return
        strength = 6 * min(1.0, (0.05 * n / (1 + len(indices))) ** 2)
        penalty = 0.25 * covered ** (2.0 / 3) + strength * np.clip(
            (near - 0.86) / 0.10, 0.0, 1.0
        )
        price = np.rint(penalty * units).astype(np.int64)
        remaining = [i for i in range(n) if i not in indices]
        if vary_cost:
            lines = original, -price - original
        else:
            lines = original - price, slope
        for area, i in winners(*lines, remaining, span):
            yield from visit(
                area, indices + (i,), covered + costs[i], np.maximum(near, vision[i])
            )

    selected = list(start)
    nearby = vision[selected].max(0) if selected else np.zeros(n)
    yield from visit(Span(), start, costs[selected].sum(0), nearby)


@dataclass(frozen=True)
class Maximum:
    weight: Fraction
    counts: tuple[int, ...]


def shared_maxima(
    trips: Iterable[Iterable[tuple[Span, tuple[int, ...]]]],
) -> list[Maximum]:
    """Maximize each aggregate independently using a single setting for all trips.

    At each knot process the value at the knot first, then the open interval
    immediately after it. Exact ties can have different counts from both sides.
    """
    events = {}
    size = None
    for intervals in trips:
        last = None
        for area, values in intervals:
            if size is None:
                size = len(values)
            if not size or len(values) != size:
                raise ValueError("Expected the same metrics for every interval.")
            if last is None:
                adjacent = area.lo == 0 and area.left
            else:
                adjacent = area.lo == last.hi and area.left != last.right
            if not adjacent:
                raise ValueError("Weight intervals must cover [0, 1] once.")
            last = area
            for point, after, sign in (
                (area.lo, not area.left, 1),
                (area.hi, area.right, -1),
            ):
                pair = events.setdefault(point, ([0] * size, [0] * size))
                for i, v in enumerate(values):
                    pair[after][i] += sign * int(v)
        if last is None or last.hi != 1 or not last.right:
            raise ValueError("Expected a complete partition on every trip.")
    if not size:
        raise ValueError("Expected at least one trip.")
    positions = sorted(events)
    state = [0] * size
    best = []
    for j, knot in enumerate(positions):
        for after, difference in enumerate(events[knot]):
            state = [a + b for a, b in zip(state, difference, strict=True)]
            if after and knot == 1:
                if any(state):
                    raise ArithmeticError("Unbalanced interval endpoints.")
                break
            point = Fraction(knot + positions[j + 1], 2) if after else Fraction(knot)
            trial = Maximum(point, tuple(state))
            if not best:
                best = [trial] * size
            else:
                for i, value in enumerate(state):
                    if value > best[i].counts[i]:
                        best[i] = trial
    return best
