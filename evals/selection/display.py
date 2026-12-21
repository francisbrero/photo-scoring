"""Measure how the same frame fared when it moved between contact sheets."""

import hashlib
import json
from itertools import combinations

import numpy as np

from . import seasons, votes

LAYOUTS = ("original", "repeat-1", "original", "more-edits-v1")
BUDGETS = (5, 10, 30)


def positions(key: str, layout: str, control: bool = False) -> np.ndarray:
    """Map each photo in file order to its zero-based position on the two pages."""
    if layout not in LAYOUTS:
        raise ValueError("Unrecognized page order.")
    if control:
        layout = f"display-control-v1/{layout}"
    if layout == "original":
        return np.arange(100)
    if layout == "more-edits-v1":
        return np.argsort(votes.display_order(key))

    def digest(j: int) -> bytes:
        return hashlib.sha256(f"{layout}/{key}/{j}".encode()).digest()

    return np.argsort(sorted(range(100), key=digest))


def observations(albums: dict, control: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Collect [trip, pair, photo, reviewer] arrays for the two different displays."""
    slots, choices = [], []
    for key, edits in sorted(albums.items()):
        if set(edits) == {"primary", "repeat"}:
            names = ("primary", "repeat")
        elif set(edits) == {"first", "second", "third", "fourth"}:
            names = ("first", "second", "third", "fourth")
        else:
            raise ValueError("Expected the two or four original edit names.")
        layouts = LAYOUTS[: len(names)]
        pairs = [
            (i, j)
            for i, j in combinations(range(len(names)), 2)
            if layouts[i] != layouts[j]
        ]
        place = np.array([positions(key, layout, control) for layout in layouts])
        rank = np.full((len(names), 100), 101)
        for i, name in enumerate(names):
            row = edits[name]
            if (
                len(set(row)) != 30
                or len(row) != 30
                or any(type(j) is not int or not 1 <= j <= 100 for j in row)
            ):
                raise ValueError("Each answer must contain 30 distinct photo numbers.")
            rank[i, np.array(row) - 1] = np.arange(1, 31)
        slots.append(place[pairs].transpose(0, 2, 1))
        choices.append(rank[pairs].transpose(0, 2, 1))
    return np.stack(slots), np.stack(choices)


def areas() -> dict[str, np.ndarray]:
    at = np.arange(100)
    row = at // 10 % 5
    col = at % 10
    vertical = (row == 0) | (row == 4)
    horizontal = (col == 0) | (col == 9)
    return {
        "page_one": at < 50,
        "top": row == 0,
        "bottom": row == 4,
        "left": col == 0,
        "right": col == 9,
        "border": vertical | horizontal,
        "corners": vertical & horizontal,
    }


def counts(slots: np.ndarray, chosen: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Count only-A, only-B, both and neither when a photo crosses this boundary."""
    side = mask[slots]
    crosses = side[..., 0] != side[..., 1]
    a = (side & chosen).any(-1)
    b = (~side & chosen).any(-1)
    return np.column_stack(
        [
            (crosses & condition).sum((1, 2))
            for condition in (a & ~b, ~a & b, a & b, ~(a | b))
        ]
    )


def summarize(counts_by_trip: np.ndarray, resamples: np.ndarray) -> dict:
    first, second, both, neither = map(int, counts_by_trip.sum(0))
    n = first + second + both + neither
    if not n:
        raise ValueError("No photos changed sides.")
    # Keep every comparison for a trip together, even across multiple editors.
    numerator = resamples @ (counts_by_trip[:, 0] - counts_by_trip[:, 1])
    denominator = resamples @ counts_by_trip.sum(1)
    change = numerator[denominator > 0] / denominator[denominator > 0]
    return {
        "pairs": n,
        "only_inside": first,
        "only_outside": second,
        "both": both,
        "neither": neither,
        "inside": (first + both) / n,
        "outside": (second + both) / n,
        "difference": (first - second) / n,
        "interval": np.quantile(change, [0.025, 0.975]).tolist(),
    }


def decisions(slots: np.ndarray, chosen: np.ndarray) -> np.ndarray:
    """Number of disagreements at [chosen cell, other cell] for the same photo."""
    discordant = chosen[..., 0] != chosen[..., 1]
    yes = slots[discordant[..., None] & chosen]
    no = slots[discordant[..., None] & ~chosen]
    return np.bincount(100 * yes + no, minlength=10000).reshape(100, 100)


def design(cells: bool) -> np.ndarray:
    at = np.arange(100)
    if cells:
        return np.eye(100)
    return np.column_stack(
        [np.eye(2)[at // 50], np.eye(5)[at // 10 % 5], np.eye(10)[at % 10]]
    )


def fit(table: np.ndarray, pairs: int, *, cells: bool) -> np.ndarray:
    """Conditional logit with ridge. The Hessian in cell space is a graph Laplacian."""
    x = design(cells)
    w = np.zeros(x.shape[1])
    n = table / pairs
    for _ in range(50):
        value = x @ w
        residual = 1 / (1 + np.exp(value[:, None] - value[None, :]))
        excess = n * residual
        grad = x.T @ (excess.sum(0) - excess.sum(1)) + 10 * w
        if abs(grad).max() < 1.0e-9:
            return value
        h = excess * (1 - residual)
        h = h + h.T
        laplacian = np.diag(h.sum(1)) - h
        w -= np.linalg.solve(x.T @ laplacian @ x + 10 * np.eye(len(w)), grad)
    raise RuntimeError("The position-only model did not converge.")


def score(table: np.ndarray, value: np.ndarray) -> dict:
    d = value[:, None] - value[None, :]
    total = int(table.sum())
    correct = int(table[d > 1.0e-10].sum())
    wrong = int(table[d < -1.0e-10].sum())
    return {
        "disagreements": total,
        "correct": correct,
        "wrong": wrong,
        "ties": total - correct - wrong,
        "fraction": correct / (correct + wrong) if correct + wrong else None,
        "loss": float(np.sum(table * np.logaddexp(0.0, -d)) / total),
    }


def bootstrap(n: int) -> np.ndarray:
    """Multiplicities of each trip, using little memory for 20,000 draws."""
    rng = np.random.default_rng(20261221)
    out = np.zeros((20000, n), np.int16)
    for i in range(0, len(out), 500):
        index = rng.integers(n, size=(500, n))
        np.add.at(out[i : i + 500], (np.arange(500)[:, None], index), 1)
    return out


def evaluate(first: dict, later: dict, *, control: bool) -> dict:
    if first.keys() & later.keys():
        raise ValueError("Use separate trips for fitting and evaluation.")
    result = {}
    params = {}
    for part, albums in (("earlier", first), ("later", later)):
        slots, ranks = observations(albums, control)
        answers = {}
        resamples = bootstrap(len(slots))
        for n in BUDGETS:
            chosen = ranks <= n
            moved = {
                k: summarize(counts(slots, chosen, v), resamples)
                for k, v in areas().items()
            }
            matrix = decisions(slots, chosen)
            metrics = {}
            for name, cells in (("additive", False), ("cells", True)):
                if part == "earlier":
                    params[n, name] = fit(matrix, slots.shape[1], cells=cells)
                metrics[name] = score(matrix, params[n, name])
            answers[n] = {"areas": moved, "models": metrics}
        result[part] = answers
    return result


if __name__ == "__main__":
    first = votes.training()
    later = seasons.training()[1]
    results = {
        name: evaluate(first, later, control=bool(flag))
        for flag, name in enumerate(("actual", "control"))
    }
    print(json.dumps(results, indent=2))
