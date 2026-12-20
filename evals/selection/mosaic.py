"""Replay independent edits made on one sheet or on four larger sheets."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from . import editor, expansion, supplement
from .repeatability import _check

PILOT = 32


def references() -> dict[str, dict[str, list[int]]]:
    """Keep the original two ten-photo edits, even where editors disagreed."""
    second = json.loads(Path(__file__).with_name("editor-repeat.json").read_text())
    rows = {
        key: {"primary": row, "repeat": second[key]}
        for key, row in editor.choices().items()
        if key != "ams"
    } | expansion.choices()
    for key, edits in supplement.choices().items():
        rows[key] = {k: v[:10] for k, v in edits.items()}
    for pair in rows.values():
        for row in pair.values():
            _check(row, 10)
    return rows


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode()).digest()


def display(key: str) -> list[int]:
    """Map one-based cell numbers to one-based positions in file digest order."""
    return sorted(range(1, 101), key=lambda i: _digest(f"mosaic-1/{key}/{i - 1}"))


def decode(key: str, row: dict, *, pilot: bool) -> dict[str, list[int]]:
    """Convert both rankings and the individual scores to file digest order."""
    names = {"sheet", "four", "individual"} if pilot else {"sheet"}
    if row.keys() != names:
        raise ValueError(f"Unexpected ballot types for {key}.")
    order = display(key)
    result = {}
    for kind, values in row.items():
        if kind == "individual":
            if len(values) != 100 or any(
                type(i) is not int or not 0 <= i <= 4 for i in values
            ):
                raise ValueError("Expected 100 integer grades from 0 to 4.")
            grades = [0] * 100
            for index, value in zip(order, values, strict=True):
                grades[index - 1] = value
            result[kind] = grades
        else:
            _check(values, 30)
            result[kind] = [order[i - 1] for i in values]
    return result


def choices() -> dict[str, dict[str, list[int]]]:
    rows = json.loads(Path(__file__).with_name("editor-mosaic.json").read_text())
    keys = sorted(
        references(), key=lambda key: _digest(f"contact-sheet-development-v1/{key}")
    )
    if rows.keys() != set(keys):
        raise ValueError("Missing or unexpected development trip.")
    return {key: decode(key, rows[key], pilot=i < PILOT) for i, key in enumerate(keys)}


def audit() -> dict:
    targets = references()
    totals = {name: Counter() for name in ("sheet", "four", "all_sheets")}
    grades = {i: {"photos": 0, "matches": 0} for i in range(5)}
    for key, row in choices().items():
        pilot = "four" in row
        for picks in targets[key].values():
            for kind in ("sheet", "four", "all_sheets") if pilot else ("all_sheets",):
                counts = totals[kind]
                edit = row["four" if kind == "four" else "sheet"]
                counts["edits"] += 1
                for n in (5, 10, 30):
                    hits = len(set(edit[:n]).intersection(picks[:n]))
                    counts[f"hits_at_{n}"] += hits
                    if n == 30:
                        counts["passed"] += int(hits >= 9)
        if pilot:
            for i, value in enumerate(row["individual"], start=1):
                grades[value]["photos"] += 1
                grades[value]["matches"] += sum(
                    i in picks for picks in targets[key].values()
                )
    return {**totals, "individual": grades}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
