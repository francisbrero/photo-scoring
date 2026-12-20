"""Audit which stories appeared in the shortlist when the exact frame did not."""

import hashlib
import json
from pathlib import Path

from .repeatability import _check, development_edits

ORDERS = Path(__file__).with_name("validation-orders.json")
DECISIONS = Path(__file__).with_name("gap-judgments.json")


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"missed-scene-v1/{text}".encode("ascii")).digest()


def missed(orders: dict, edits: dict) -> dict[str, list[int]]:
    if orders.keys() != edits.keys():
        raise ValueError("Expected one ranking for each development trip.")
    result = {}
    for key, order in orders.items():
        _check(order, 100)
        picked = set().union(*edits[key].values())
        absent = picked.difference(order[:30])
        if absent:
            result[key] = sorted(absent)
    return result


def assignments(orders: dict, absent: dict) -> list[list[tuple]]:
    """One page per trip with a miss. Repeats use a new placement and editor."""
    groups = [[], [], []]
    keys = sorted(absent, key=lambda k: _digest(f"trip/{k}"))
    for i, key in enumerate(keys):
        for repeat in range(2 if i < 18 else 1):
            n = (i + repeat) % 3

            def shuffle(frame, prefix=f"{n}/{key}/"):
                return _digest(f"{prefix}{frame}")

            suggestions = sorted(orders[key][:30], key=shuffle)
            questions = sorted(absent[key], key=shuffle)
            groups[n].append((key, repeat, suggestions, questions))
    for n, group in enumerate(groups):
        group.sort(key=lambda t: _digest(f"show/{n}/{t[0]}"))
    return groups


def validate(data: dict, orders: dict, absent: dict) -> None:
    """A positive judgment must point to a real suggestion on the same trip."""
    if data.keys() != absent.keys():
        raise ValueError("Expected all and only the trips with missed frames.")
    double = set(sorted(absent, key=lambda k: _digest(f"trip/{k}"))[:18])
    for key, frames in absent.items():
        rows = data[key]
        if len(rows) != len(frames):
            raise ValueError(f"Wrong count of missed photos for {key}.")
        for frame, row in zip(frames, rows, strict=True):
            if (
                len(row) != (5 if key in double else 3)
                or any(type(v) is not int for v in row)
                or row[0] != frame
            ):
                raise ValueError(f"Incorrect frame or number of judgments for {key}.")
            for grade, other in zip(row[1::2], row[2::2], strict=True):
                if grade == 0 and other == 0:
                    continue
                if grade not in (1, 2) or other not in orders[key][:30]:
                    raise ValueError(f"Invalid grade or match for {key}.")


def report(data: dict, edits: dict) -> dict:
    """A seen story and a near substitute both remain exact misses."""
    unique = [0] * 3
    table = [[0] * 3 for _ in range(3)]
    refs = {label: [0] * 3 for label in ("primary", "repeat")}
    strongest = [0] * 3
    for key, rows in data.items():
        for frame, grade, _, *extra in rows:
            unique[grade] += 1
            if extra:
                table[grade][extra[0]] += 1
            for label, picks in edits[key].items():
                refs[label][grade] += frame in picks
                strongest[grade] += frame in picks[:5]
    return {
        "trips_with_misses": len(data),
        "distinct_misses": unique,
        "misses_by_edit": refs,
        "missed_selections": [sum(pair) for pair in zip(*refs.values(), strict=True)],
        "missed_strongest": strongest,
        "repeat_table": table,
        "double_reviewed": sum(map(sum, table)),
        "same_grade": sum(table[i][i] for i in range(3)),
        "agree_on_presence": table[0][0] + sum(sum(row[1:]) for row in table[1:]),
    }


def run(path: Path = DECISIONS) -> dict:
    edits = development_edits()
    orders = json.loads(ORDERS.read_text(encoding="utf-8"))
    data = json.loads(path.read_text(encoding="utf-8"))
    validate(data, orders, missed(orders, edits))
    return report(data, edits)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
