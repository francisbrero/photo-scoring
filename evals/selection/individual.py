"""Compare blind individual ratings with independent whole-album edits."""

import argparse
import hashlib
import json
from pathlib import Path

from . import mosaic, repetitions, supplement
from .repeatability import _check

RATINGS = Path(__file__).with_name("individual-ratings.json")


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"isolated-merit-v1/{text}".encode("ascii")).digest()


def sample(key: str) -> list[int]:
    """One-based photo numbers in the fixed sample, repeats first."""
    return sorted(range(1, 101), key=lambda j: _digest(f"frame/{key}/{j}"))[:18]


def assignments() -> list[list[tuple[str, int, int]]]:
    """Return each editor's pages in reading order with a first or repeat flag."""
    groups = [[], [], []]
    keys = sorted(repetitions.trips(), key=lambda key: _digest(f"trip/{key}"))
    for i, key in enumerate(keys):
        for j, frame in enumerate(sample(key)):
            groups[(i + j) % 3].append((key, frame, 0))
            if j < 2:
                groups[(i + j + 1) % 3].append((key, frame, 1))
    for n, group in enumerate(groups):
        group.sort(key=lambda t: _digest(f"show/{n}/{t[0]}/{t[1]}"))
    return groups


def ratings(path: Path = RATINGS) -> dict[str, list[list[int]]]:
    """Read frame number, first grade, and second grade where assigned."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != set(repetitions.trips()):
        raise ValueError("Expected only the 429 permitted training albums.")
    for key, rows in data.items():
        if not isinstance(rows, list) or len(rows) != 18:
            raise ValueError(f"Expected eighteen frames in {key}.")
        for j, frame in enumerate(sample(key)):
            row = rows[j]
            if (
                not isinstance(row, list)
                or len(row) != 2 + (j < 2)
                or any(type(i) is not int for i in row)
                or row[0] != frame
                or any(not 0 <= grade <= 4 for grade in row[1:])
            ):
                raise ValueError(f"Invalid frame or grades in {key} at {j + 1}.")
    return data


def agreement(data: dict[str, list[list[int]]]) -> dict:
    """Count each frame once. Use repeat grades for the agreement table only."""
    first = [0] * 5
    table = [[0] * 5 for _ in range(5)]
    for rows in data.values():
        for _, grade, *other in rows:
            first[grade] += 1
            if other:
                table[grade][other[0]] += 1
    return {
        "grades": first,
        "repeat_table": table,
        "repeated": sum(map(sum, table)),
        "same": sum(table[i][i] for i in range(5)),
        "within_one": sum(
            count
            for i, row in enumerate(table)
            for j, count in enumerate(row)
            if abs(i - j) <= 1
        ),
    }


def compare(data: dict[str, list[list[int]]], orders: dict[str, list[int]]) -> list:
    """Count the two independent edits separately. A grade never defines a hit."""
    if set(orders) != set(supplement.VALIDATION_FOLDS):
        raise ValueError("Expected the complete set of validation orders.")
    references = mosaic.references()
    result = [dict(photos=0, picks=0, found=0, reviewed=0) for _ in range(5)]
    for key, order in orders.items():
        _check(order, 100)
        if key == "ams":
            continue
        reviewed = set(order[:30])
        for frame, grade, *_ in data[key]:
            counts = result[grade]
            picked = sum(frame in edit for edit in references[key].values())
            counts["photos"] += 1
            counts["picks"] += picked
            if frame in reviewed:
                counts["reviewed"] += 1
                counts["found"] += picked
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders", type=Path, help="fit_visual validation orders")
    args = parser.parse_args()
    rows = ratings()
    report = agreement(rows)
    if args.orders:
        report["development"] = compare(rows, json.loads(args.orders.read_text()))
    print(json.dumps(report, indent=2))
