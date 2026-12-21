"""Hindsight limits from unanimous comparisons. This never supplies a ranking."""

from itertools import combinations
from typing import NamedTuple

import numpy as np


class Limit(NamedTuple):
    matches: int
    first_slots: int
    second_slots: int
    both_slots: int


def _union(bits: tuple[int, ...]) -> int:
    result = 0
    for bit in bits:
        result |= bit
    return result


def _matches(costs: dict[int, int], edits: tuple[int, int], budget: int) -> int:
    """Search unions of prerequisites, not permutations of the full album."""
    # A pick costing more than the entire budget can never earn credit.
    possible = {f: cost for f, cost in costs.items() if cost.bit_count() <= budget}
    targets = sorted(possible, key=lambda bit: possible[bit].bit_count())
    # An upper bound for the unvisited suffix counts each pick once per edit.
    credit = [sum(bool(bit & mask) for mask in edits) for bit in targets]
    remaining = [0] * (len(targets) + 1)
    for i in reversed(range(len(targets))):
        remaining[i] = remaining[i + 1] + credit[i]
    best = 0

    def visit(i: int, taken: int, total: int) -> None:
        nonlocal best
        if total > best:
            best = total
        if total + remaining[i] <= best:
            return
        added = taken | possible[targets[i]]
        if added.bit_count() <= budget:
            visit(i + 1, added, total + credit[i])
        if added != taken:
            visit(i + 1, taken, total)

    visit(0, 0, 0)
    return best


def limit(
    scores: np.ndarray,
    edits: np.ndarray,
    budget: int,
    needed: int,
    fixed: tuple[int, ...] = (),
) -> Limit:
    """Give each trip the best possible choices respecting strict dominance.

    Larger values are better. The fixed prefix is exempt from the comparison
    rule and always counts against the budget. Two edits share the shortlist.
    Only exact photo indices, numbered from zero, receive credit.
    """
    if (
        scores.ndim != 2
        or not scores.shape[1]
        or not np.isfinite(scores).all()
        or edits.ndim != 2
        or len(edits) != 2
        or not np.issubdtype(edits.dtype, np.integer)
        or not 1 <= needed <= edits.shape[1]
        or not len(fixed) <= budget <= len(scores)
    ):
        raise ValueError("Expected finite scores, two edits and a valid budget.")
    for row in (*edits, fixed):
        if len(set(row)) != len(row) or any(
            not isinstance(i, (int, np.integer)) or not 0 <= i < len(scores)
            for i in row
        ):
            raise ValueError("Photo indices must be distinct and in range.")

    def bit(i: int) -> int:
        return 1 << int(i)

    forced = _union(tuple(map(bit, fixed)))
    costs = {}
    for i in np.unique(edits):
        ahead = np.flatnonzero(np.all(scores > scores[i], axis=1))
        costs[bit(i)] = (
            0
            if forced & bit(i)
            else (bit(i) | _union(tuple(map(bit, ahead)))) & ~forced
        )

    first, second = (tuple(map(bit, row)) for row in edits)

    def options(row: tuple[int, ...]) -> set[int]:
        # A target can already be met partway through the fixed prefix.
        partial, wanted = 0, _union(row)
        for i in fixed:
            partial |= bit(i)
            if (partial & wanted).bit_count() >= needed:
                return {partial}
        return {
            forced | _union(group)
            for group in combinations((costs[t] for t in row), needed)
        }

    a, b = options(first), options(second)
    return Limit(
        _matches(costs, (_union(first), _union(second)), budget - len(fixed)),
        min(mask.bit_count() for mask in a),
        min(mask.bit_count() for mask in b),
        min((u | v).bit_count() for u in a for v in b),
    )
