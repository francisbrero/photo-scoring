"""Exact small-set selection under the penalties in ORDER-AVERAGE.md."""

from dataclasses import dataclass
from functools import lru_cache
import math
from typing import Literal

import numpy as np

Rule = Literal["mean", "midpoint", "pairs"]


@dataclass(frozen=True)
class Search:
    photos: tuple[int, ...]
    utility: float
    nodes: int
    evaluated: int


@lru_cache(maxsize=15)
def _weights(degree: int) -> np.ndarray:
    """A focal photo's rank among its interacting partners is uniform."""
    w = np.array([1 / ((degree + 1) * math.comb(degree, j)) for j in range(degree + 1)])
    counts = np.array([m.bit_count() for m in range(1 << degree)])
    return w[counts]


def _cost(x):
    return 0.25 * np.power(x, 2 / 3)


def _overlap(fixed: float, add: np.ndarray, rule: Rule) -> float:
    """Additional cost over the fixed prefix, for one row of the interaction matrix."""
    if not len(add):
        return 0.0
    if rule == "pairs":
        return float(0.5 * (_cost(fixed + add) - _cost(fixed)).sum())
    if rule == "midpoint":
        return float(_cost(fixed + 0.5 * add.sum()) - _cost(fixed))
    sums = np.empty(1 << len(add))
    sums[0] = fixed
    for j, value in enumerate(add):
        m = 1 << j
        sums[m : 2 * m] = sums[:m] + value
    return float(_weights(len(add)) @ _cost(sums) - _cost(fixed))


def _coefficients(multipliers: np.ndarray) -> np.ndarray:
    """Expected multiplier on each descending improvement to a maximum."""
    k = multipliers.shape[1]
    # At rank r+1, the m strongest partners avoid r predecessor slots
    # in C(k-1-m, r) subsets of those k-1 possible slots.
    survival = np.array(
        [
            [math.comb(k - 1 - m, r) / math.comb(k - 1, r) for r in range(k)]
            for m in range(k)
        ]
    )
    return multipliers @ (survival[:-1] - survival[1:]).T / k


def _slope(x: np.ndarray, length: np.ndarray) -> np.ndarray:
    """Slope of a lower chord of the concave overlap cost. Zero for an unused edge."""
    return np.divide(
        _cost(x + length) - _cost(x),
        length,
        out=np.zeros_like(length),
        where=length > 0,
    )


def _lower(fixed: np.ndarray, add: np.ndarray, k: int, rule: Rule) -> np.ndarray:
    """A nonnegative directed charge per edge, valid for every size-k completion."""
    if k == 1:
        return np.zeros_like(add)
    if rule == "pairs":
        return 0.5 * (_cost(fixed[:, None] + add) - _cost(fixed[:, None]))
    most = np.sort(add, axis=1)[:, ::-1][:, : k - 1].cumsum(axis=1)
    if rule == "midpoint":
        scale = 0.5 * _slope(fixed, 0.5 * most[:, -1])
    else:
        # Given r predecessors, a particular partner is present with probability
        # r/(k-1) and the total added overlap is at most the sum of the r largest.
        r = np.arange(1, k)
        scale = (_slope(fixed[:, None], most) @ r) / (k * (k - 1))
    return scale[:, None] * add


class Shortlist:
    """Row i, column j describes the effect of seeing j before i.

    The prefix contributes a fixed overlap sum and a starting maximum for each
    kind of penalty. Each maximum has a separate multiplier at every open rank.
    """

    def __init__(
        self,
        merit: np.ndarray,
        fixed: np.ndarray,
        overlap: np.ndarray,
        maxima: np.ndarray,
        prior: np.ndarray,
        multipliers: np.ndarray,
        forbidden: np.ndarray,
    ):
        arrays = [
            np.array(v, dtype=np.float64, copy=True)
            for v in (merit, fixed, overlap, maxima, prior, multipliers)
        ]
        price, p, add, high, base, weight = arrays
        if price.ndim != 1 or weight.ndim != 2:
            raise ValueError(
                "Expected one merit per candidate and a matrix of multipliers."
            )
        self.n = len(price)
        t, k = weight.shape
        self.k = k
        n = self.n
        self.block = np.asarray(forbidden, dtype=bool).copy()
        if (
            not 1 <= k <= min(n, 15)
            or t == 0
            or p.shape != (n,)
            or add.shape != (n, n)
            or high.shape != (t, n, n)
            or base.shape != (t, n)
            or self.block.shape != (n, n)
            or not np.array_equal(self.block, self.block.T)
        ):
            raise ValueError(
                "Expected consistent shapes, at most 15 slots and symmetric exclusions."
            )
        if any(not np.isfinite(a).all() for a in arrays) or any(
            (a < 0).any() for a in arrays[1:]
        ):
            raise ValueError("Expected finite merits and finite nonnegative penalties.")
        self.fixed = p
        self.add = add
        np.fill_diagonal(self.add, 0)
        np.fill_diagonal(self.block, False)
        self.merit = price - _cost(p) - (weight.mean(1)[:, None] * base).sum(0)
        self.extra = np.maximum(high - base[:, :, None], 0)
        self.extra[:, np.arange(n), np.arange(n)] = 0
        self.cf = _coefficients(weight)

    def edge_bound(self, rule: Rule) -> np.ndarray:
        """Symmetric lower bound charged once per unordered pair, exact for 'pairs'."""
        if rule not in ("mean", "midpoint", "pairs"):
            raise ValueError("Unknown combination rule.")
        result = _lower(self.fixed, self.add, self.k, rule)
        if self.k > 1:
            for v, w in zip(self.extra, self.cf, strict=True):
                if rule == "pairs":
                    result += v * w[0]
                else:
                    # An edge cannot rank lower in a subset than in its entire row.
                    rank = np.argsort(np.argsort(-v, kind="stable"), kind="stable")
                    result += v * np.minimum.accumulate(w)[np.minimum(rank, self.k - 2)]
        result += result.T.copy()
        result[self.block] = np.inf
        return result

    def _charge(self, i: int, others: np.ndarray, rule: Rule) -> float:
        add = self.add[i, others]
        cost = _overlap(self.fixed[i], add[add > 0], rule)
        a = self.extra[:, i, others]
        if rule == "pairs":
            return cost + float((a * self.cf[:, :1]).sum())
        return cost + float(
            (np.sort(a, axis=1)[:, ::-1] * self.cf[:, : len(others)]).sum()
        )

    def value(self, photos: tuple[int, ...], rule: Rule = "mean") -> float:
        """Score a complete set. Input order is irrelevant."""
        if (
            len(photos) != self.k
            or len(set(photos)) != self.k
            or any(not 0 <= i < self.n for i in photos)
            or rule not in ("mean", "midpoint", "pairs")
        ):
            raise ValueError("Expected distinct in-range candidates and a known rule.")
        idx = np.array(sorted(photos), dtype=int)
        if self.block[np.ix_(idx, idx)].any():
            return -math.inf
        return float(
            self.merit[idx].sum()
            - math.fsum(self._charge(i, idx[idx != i], rule) for i in idx)
        )

    def choose(
        self, rule: Rule = "mean", initial: tuple[int, ...] | None = None
    ) -> Search:
        """Branch on the next compatible candidate. Never restrict the candidate pool."""
        lower = self.edge_bound(rule)
        best = None
        high = -math.inf
        examined = nodes = 0
        # A cushion applies only to pruning, never to the comparison at a leaf.
        pad = 1e-11 * (1 + self.k * float(abs(self.merit).max()))

        def evaluate(group: tuple[int, ...]) -> None:
            nonlocal high, best, examined
            group = tuple(sorted(group))
            actual = self.value(group, rule)
            examined += 1
            if math.isfinite(actual) and (
                actual > high or (actual == high and (best is None or group < best))
            ):
                best, high = group, actual

        if initial is not None:
            evaluate(initial)

        def visit(
            picked: tuple[int, ...],
            value: float,
            indices: np.ndarray,
            gains: np.ndarray,
        ) -> None:
            nonlocal nodes
            nodes += 1
            need = self.k - len(picked)
            if len(indices) < need:
                return
            order = np.argsort(-gains, kind="stable")
            indices, gains = indices[order], gains[order]
            # value and gains already include the lower bound against all selected
            # partners. Ignoring the remaining mutual costs can only increase utility.
            for j in range(len(indices) - need + 1):
                if value + float(gains[j : j + need].sum()) < high - pad:
                    return
                i = int(indices[j])
                group = (*picked, i)
                if need == 1:
                    evaluate(group)
                    continue
                rest = indices[j + 1 :]
                estimate = gains[j + 1 :] - lower[i, rest]
                ok = np.isfinite(estimate)
                visit(group, value + float(gains[j]), rest[ok], estimate[ok])

        visit((), 0.0, np.arange(self.n), self.merit)
        if best is None:
            raise ValueError("No compatible set of the requested size.")
        return Search(best, high, nodes, examined)
