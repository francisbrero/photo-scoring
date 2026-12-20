"""Audit independent judgments of three visual cues on development trips."""

import hashlib
import json
from pathlib import Path

from . import gaps, supplement
from .repeatability import _check, development_edits

LABELS = Path(__file__).with_name("visible-cues.json")
CUES = {"moment": 1, "setting": 2, "form": 4}


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"visible-cues-v1/{text}".encode("ascii")).digest()


def assignments() -> list[list[tuple[str, int, list[int]]]]:
    """One shuffled page per trip, with the first nine read by two reviewers."""
    trips = supplement.VALIDATION_FOLDS.keys() - {"ams"}
    groups = [[], [], []]
    for i, key in enumerate(sorted(trips, key=lambda k: _digest(f"trip/{k}"))):
        for repeat in range(2 if i < 9 else 1):
            n = (i + repeat) % 3
            prefix = f"frame/{n}/{key}/"
            frames = sorted(range(1, 101), key=lambda j, p=prefix: _digest(f"{p}{j}"))
            groups[n].append((key, repeat, frames))
    for n, group in enumerate(groups):
        group.sort(key=lambda t: _digest(f"show/{n}/{t[0]}"))
    return groups


def judgments(path: Path = LABELS) -> dict[str, list[str]]:
    """A digit per photo in file hash order. A second string is for agreement only."""
    data = json.loads(path.read_text(encoding="utf-8"))
    counts = {}
    for group in assignments():
        for key, repeat, _ in group:
            counts[key] = max(counts.get(key, 0), 1 + repeat)
    if not isinstance(data, dict) or data.keys() != counts.keys():
        raise ValueError("Expected the 141 eligible development trips.")
    for key, rows in data.items():
        if (
            not isinstance(rows, list)
            or len(rows) != counts[key]
            or any(
                not isinstance(s, str) or len(s) != 100 or set(s) - set("01234567")
                for s in rows
            )
        ):
            raise ValueError(f"Invalid visual cues for {key}.")
    return data


def agreement(data: dict[str, list[str]]) -> dict:
    """Compare two reviewers' answers on the same photos after undoing the shuffles."""
    seen = same = 0
    tables = {name: [[0, 0], [0, 0]] for name in CUES}
    for rows in data.values():
        if len(rows) == 1:
            continue
        for a, b in zip(*rows, strict=True):
            seen += 1
            same += a == b
            for name, bit in CUES.items():
                tables[name][bool(int(a) & bit)][bool(int(b) & bit)] += 1
    return {"photos": seen, "identical": same, "tables": tables}


def compare(data: dict[str, list[str]], edits: dict, orders: dict) -> dict:
    """Count photos once per album, and each original editor's choices separately."""
    if data.keys() != edits.keys() - {"ams"} or edits.keys() != orders.keys():
        raise ValueError("Expected a complete set of edits, cues and rankings.")
    rows = [dict(photos=0, reviewed=0, picks=0, missed=0) for _ in range(8)]
    for key, (primary, *_) in data.items():
        _check(orders[key], 100)
        shown = set(orders[key][:30])
        for frame, token in enumerate(primary, 1):
            votes = sum(frame in edit for edit in edits[key].values())
            row = rows[int(token)]
            row["photos"] += 1
            row["reviewed"] += frame in shown
            row["picks"] += votes
            if frame not in shown:
                row["missed"] += votes
    totals = {
        name: {
            column: sum(row[column] for i, row in enumerate(rows) if i & bit)
            for column in rows[0]
        }
        for name, bit in {**CUES, "any": 7}.items()
    }
    return {"combinations": rows, "by_cue": totals}


if __name__ == "__main__":
    data = judgments()
    rankings = json.loads(gaps.ORDERS.read_text(encoding="utf-8"))
    result = compare(data, development_edits(), rankings)
    print(json.dumps({"agreement": agreement(data), **result}, indent=2))
