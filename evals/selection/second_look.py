"""Reproduce the candidate sets and anonymous numbering in SECOND-LOOK.md."""

import hashlib
import json
from fractions import Fraction
from pathlib import Path

from . import votes

GROUP = 48


def _digest(path: str) -> bytes:
    return hashlib.sha256(f"second-look-v1/{path}".encode()).digest()


def sample() -> list[str]:
    return sorted(votes.training(), key=lambda key: _digest(f"sample/{key}"))


def candidates(key: str, prior: dict) -> dict[int, int]:
    """Only the first two full-length edits determine which photos are shown."""
    a, b = prior["first"], prior["second"]
    excluded = set(a[:10]) | set(b[:10])
    reserve = [set(a[10:30]), set(b[10:30])]
    ordered = sorted(
        set(range(1, 101)) - excluded,
        key=lambda n: (
            n not in reserve[0] and n not in reserve[1],
            _digest(f"fill/{key}/{n}"),
        ),
    )
    return {i: sum(i in row for row in reserve) for i in ordered[:50]}


def layout(group: int, reviewer: int) -> dict[str, list[int]]:
    """One-based digest positions in the order each editor sees the pages."""
    if group not in range(6) or reviewer not in (0, 1):
        raise ValueError("Invalid group or reviewer.")
    original = votes.training()
    keys = sample()[group * GROUP : (group + 1) * GROUP]
    pages = sorted(keys, key=lambda key: _digest(f"pages/{reviewer}/{key}"))
    return {
        key: sorted(
            candidates(key, original[key]),
            key=lambda n: _digest(f"photos/{reviewer}/{key}/{n}"),
        )
        for key in pages
    }


def decode(group: int, reviewer: int, pages: list[list[int]]) -> dict[str, list[int]]:
    if len(pages) != GROUP:
        raise ValueError("Expected 48 pages.")
    order = layout(group, reviewer)
    result = {}
    for (key, photos), row in zip(order.items(), pages, strict=True):
        if (
            not isinstance(row, list)
            or len(row) != 10
            or any(type(n) is not int or n not in range(1, 51) for n in row)
            or len(set(row)) != 10
        ):
            raise ValueError(
                "Expected ten different one-based display numbers per page."
            )
        result[key] = [photos[n - 1] for n in row]
    return result


def control(counts: dict[int, int]) -> dict[int, Fraction]:
    """Ten slots, splitting the last positions equally within a tied group."""
    cutoff = sorted(counts.values(), reverse=True)[9]
    remaining = 10 - sum(n > cutoff for n in counts.values())
    tied = Fraction(remaining, sum(n == cutoff for n in counts.values()))
    return {i: tied if n == cutoff else Fraction(n > cutoff) for i, n in counts.items()}


def compare(original: dict, first: dict, second: dict) -> dict:
    if (
        not first
        or first.keys() != second.keys()
        or not first.keys() <= original.keys()
    ):
        raise ValueError("Both edits must cover the same known trips.")
    shared = [0, 0]
    hits = [[0] * 3 for _ in range(2)]
    targets = [0] * 3
    expected = [Fraction()] * 3
    for key in first:
        earlier = original[key]
        offered = candidates(key, earlier)
        probability = control(offered)
        for j, k in enumerate((5, 10)):
            shared[j] += len(set(first[key][:k]) & set(second[key][:k]))
        for edit in ("third", "fourth"):
            for n in earlier[edit][:10]:
                if n in offered:
                    group = offered[n]
                    targets[group] += 1
                    expected[group] += probability[n]
                    hits[0][group] += n in first[key]
                    hits[1][group] += n in second[key]
    target = sum(targets)
    delta = (Fraction(sum(map(sum, hits)), 2) - sum(expected)) / (target or 1)
    result = {
        "trips": len(first),
        "shared": shared,
        "eligible": targets,
        "found": hits,
        "control": [float(x) for x in expected],
        "difference": float(delta) if target else None,
    }
    if len(first) == GROUP:
        result["continue"] = bool(
            target and shared[1] >= 192 and delta >= Fraction(1, 10)
        )
    return result


def responses(groups: list, start: int = 0) -> tuple[dict, dict]:
    a, b = {}, {}
    for g, group in enumerate(groups, start):
        if not isinstance(group, list) or len(group) != 2:
            raise ValueError("Two independent edits are required.")
        a.update(decode(g, 0, group[0]))
        b.update(decode(g, 1, group[1]))
    return a, b


def replay() -> dict:
    original = votes.training()
    path = Path(__file__).with_name("second-look-edits.json")
    groups = json.loads(path.read_text(encoding="utf-8"))
    if len(groups) not in (1, 6):
        raise ValueError("Expected the pilot or all six groups.")
    report = {"pilot": compare(original, *responses(groups[:1]))}
    if len(groups) > 1:
        report["remaining"] = compare(original, *responses(groups[1:], start=1))
    return report


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
