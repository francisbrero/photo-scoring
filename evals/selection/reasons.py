"""Reproduce the sample and agreement measures for the two reason judgments."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from . import votes

CATEGORIES = "ABCDE"


def sample(key: str, panel: dict[str, list[int]]) -> dict[int, int]:
    """Recover the 24 digest positions and how many edits selected each."""
    if len(panel) != 4 or any(
        len(row) != 30
        or any(type(i) is not int or not 1 <= i <= 100 for i in row)
        or len(set(row)) != 30
        for row in panel.values()
    ):
        raise ValueError("Expected four complete selections from 100 photos.")
    counts = Counter(index for row in panel.values() for index in row[:10])
    if len(counts) > 24:
        raise ValueError("More than 24 photos were selected.")

    def priority(index: int) -> bytes:
        return hashlib.sha256(f"reason-v1/fill/{key}/{index}".encode()).digest()

    others = sorted(set(range(1, 101)) - counts.keys(), key=priority)
    chosen = set(counts).union(others[: 24 - len(counts)])
    return {i: counts[i] for i in sorted(chosen)}


def order(trips: dict[str, dict[int, int]], reviewer: int) -> list[tuple[str, int]]:
    """One review of each sampled frame, shuffled independently of its votes."""
    if reviewer not in (0, 1):
        raise ValueError("Expected reviewer 0 or 1.")

    def priority(item: tuple[str, int]) -> bytes:
        key, index = item
        return hashlib.sha256(f"reason-v1/{reviewer}/{key}/{index}".encode()).digest()

    return sorted(((k, i) for k, row in trips.items() for i in row), key=priority)


def agreement(rows: list[tuple[int, str, str]]) -> dict:
    """Compare the two ratings with the primary visual reason kept separate."""
    if not rows:
        raise ValueError("No reviews supplied.")
    reasons = [[0] * 5 for _ in range(5)]
    grades = [[0] * 3 for _ in range(3)]
    impact = [[0] * 3 for _ in range(5)]
    for count, first, second in rows:
        if type(count) is not int or count not in range(5):
            raise ValueError("Expected zero to four selection votes.")
        for choice in first, second:
            if (
                not isinstance(choice, str)
                or len(choice) != 2
                or choice[0] not in CATEGORIES
                or choice[1] not in "012"
            ):
                raise ValueError("Invalid reason or strength grade.")
            impact[count][int(choice[1])] += 1
        reasons[CATEGORIES.index(first[0])][CATEGORIES.index(second[0])] += 1
        grades[int(first[1])][int(second[1])] += 1
    n = len(rows)
    same = sum(row[i] for i, row in enumerate(reasons))
    expected = sum(sum(a) * sum(b) for a, b in zip(reasons, zip(*reasons), strict=True))
    denom = n**2 - expected
    kappa = (n * same - expected) / denom if denom else None
    exact = sum(row[i] for i, row in enumerate(grades))
    within = n - grades[0][2] - grades[2][0]
    return {
        "photos": n,
        "reasons": reasons,
        "same_reason": same,
        "kappa": kappa,
        "use_reason": same * 2 >= n and kappa is not None and kappa >= 0.30,
        "grades": grades,
        "same_grade": exact,
        "within_one": within,
        "use_grade": exact * 2 >= n and within * 10 >= 9 * n,
        "grades_by_votes": impact,
    }


def compare(
    selections: dict[str, dict[str, list[int]]], reviews: dict[str, list[list]]
) -> dict:
    """Require one pair of judgments per frame in independently recovered order."""
    if selections.keys() != reviews.keys():
        raise ValueError("Review and training trips differ.")
    rows = []
    for key, panel in selections.items():
        counts = sample(key, panel)
        observed = reviews[key]
        if (
            not isinstance(observed, list)
            or any(
                not isinstance(row, list) or len(row) != 3 or type(row[0]) is not int
                for row in observed
            )
            or [row[0] for row in observed] != list(counts)
        ):
            raise ValueError(f"{key} does not match the sampled frames.")
        rows.extend((counts[i], a, b) for i, a, b in observed)
    return agreement(rows)


def replay() -> dict:
    panels = votes.training()
    responses = json.loads(
        Path(__file__).with_name("reason-reviews.json").read_text(encoding="utf-8")
    )
    pilot = {f"u{i:03}" for i in range(1, 25)}
    if len(panels) != 288 or panels.keys() != responses.keys():
        raise ValueError("Incomplete panel or unexpected trip.")
    summary = {}
    for key, keys in [
        ("pilot", pilot),
        ("remaining", panels.keys() - pilot),
        ("all", set(panels)),
    ]:
        summary[key] = compare(
            {k: panels[k] for k in keys}, {k: responses[k] for k in keys}
        )
    return summary


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
