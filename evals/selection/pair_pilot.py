"""Replay paired judgments in both orders on the 24 training albums."""

import json
import math
from collections import Counter
from pathlib import Path

from . import supplement
from .repeatability import _check

TRIPS = tuple(f"u{i:03}" for i in range(1, 25))
WINDOWS = {"opening": (8, 5), "coverage": (15, 10)}


def tally(rounds: list, opponents: int, votes: Counter[int]) -> Counter[str]:
    """Each record holds two one-based photo numbers, two A−B margins and two valid bits."""
    if not isinstance(rounds, list) or len(rounds) != 3:
        raise ValueError("Expected three opponent assignments.")
    seen = set()
    sides = None
    totals = Counter()
    for rows in rounds:
        if not isinstance(rows, list) or len(rows) != opponents:
            raise ValueError("Incomplete pairing.")
        if any(not isinstance(row, list) or len(row) != 5 for row in rows):
            raise ValueError("Expected two photos, two margins and a validity mask.")
        _check([cell for row in rows for cell in row[:2]], 2 * opponents)
        groups = [{row[k] for row in rows} for k in (0, 1)]
        if sides is not None and sides != groups:
            raise ValueError("Changed the two halves of the comparison.")
        sides = groups
        for a, b, forward, reverse, valid in rows:
            if (a, b) in seen:
                raise ValueError("Repeated pair.")
            seen.add((a, b))
            if type(valid) is not int or not 0 <= valid <= 3:
                raise ValueError("Invalid answer mask.")
            if not all(
                type(x) in (float, int) and math.isfinite(x) for x in (forward, reverse)
            ):
                raise ValueError("Invalid margin.")
            totals["pairs"] += 1
            totals["valid"] += valid.bit_count()
            totals["stable"] += (forward < 0 < reverse) or (reverse < 0 < forward)
            totals["prefers_a"] += (forward > 0) + (reverse > 0)
            totals["tied_answers"] += (forward == 0) + (reverse == 0)
            delta = votes[a] - votes[b]
            if delta:
                # The higher-ranked photo appears first in the forward presentation.
                totals["decisions"] += 1
                totals["original_wins"] += delta > 0
                totals["wins"] += (forward - reverse) * delta > 0
                totals["ties"] += forward == reverse
    return totals


def passes(totals: Counter[str]) -> bool:
    """Count half a match for ties. Equal votes do not express a preference."""
    return (
        totals["pairs"] > 0
        and 100 * totals["valid"] >= 95 * 2 * totals["pairs"]
        and 100 * totals["stable"] >= 70 * totals["pairs"]
        and 2 * totals["wins"] + totals["ties"] > totals["decisions"]
    )


def compare(data: dict) -> dict:
    if not isinstance(data, dict) or set(data) != set(TRIPS):
        raise ValueError("Expected the first 24 training trips.")
    if any(
        not isinstance(row, dict) or row.keys() != WINDOWS.keys()
        for row in data.values()
    ):
        raise ValueError("Both comparisons are required on every trip.")
    edits = supplement.choices()
    result = {}
    for name, (opponents, n) in WINDOWS.items():
        total = Counter()
        for key in TRIPS:
            votes = Counter(i for edit in edits[key].values() for i in edit[:n])
            total.update(tally(data[key][name], opponents, votes))
        result[name] = dict(total, eligible=passes(total))
    return result


if __name__ == "__main__":
    path = Path(__file__).with_name("pair-pilot.json")
    print(json.dumps(compare(json.loads(path.read_text(encoding="utf-8"))), indent=2))
