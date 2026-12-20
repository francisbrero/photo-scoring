"""Audit changes in membership after the first fifteen app suggestions."""

import json
from pathlib import Path

from . import completion, gaps, supplement
from .repeatability import _check, development_edits

CHANGES = Path(__file__).with_name("context-changes.json")
VARIANTS = (
    "set12",
    "set16",
    "set22",
    "fg",
    "pe",
    "pe_set",
    "pe_fg",
    "pe_text",
    "joint",
    "edge",
    "edge_more",
    "single",
    "middle",
    "last",
    "radio",
    "extended",
    "extended_low",
    "regional",
    "attention",
    "salient",
    "control",
    "diverse",
    "roles",
    "condition",
    "sequence",
    "combined",
    "larger",
    "topics",
    "descriptor",
    "rivals",
    "five",
    "eight",
    "coverage",
)


def apply(order: list[int], changed: list[int]) -> list[int]:
    """Toggle one-based ranks, never touching the locked fifteen."""
    _check(order, 100)
    if (
        not isinstance(changed, list)
        or any(type(i) is not int or not 16 <= i <= 100 for i in changed)
        or len(set(changed)) != len(changed)
        or len(changed) != 2 * sum(i <= 30 for i in changed)
    ):
        raise ValueError(
            "Each removal at 16–30 requires one distinct addition at 31–100."
        )
    positions = set(range(16, 31)).symmetric_difference(changed)
    return [order[i - 1] for i in sorted(positions)]


def load_changes(path: Path = CHANGES) -> tuple[dict, dict]:
    """Keep the original order with the one-based changes it defines."""
    swaps = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(swaps, dict) or swaps.keys() != set(VARIANTS):
        raise ValueError(
            f"Expected all {len(VARIANTS)} frozen development comparisons."
        )
    rows = json.loads(gaps.ORDERS.read_text(encoding="utf-8"))
    if rows.keys() != supplement.VALIDATION_FOLDS.keys():
        raise ValueError("Expected the 142 development trips including the pilot.")
    for entry in swaps.values():
        if not isinstance(entry, dict) or entry.keys() - rows.keys():
            raise ValueError("Unknown trip in membership changes.")
    return rows, swaps


def audit(path: Path = CHANGES) -> dict:
    rows, swaps = load_changes(path)
    refs = development_edits()
    result = {}
    for name in VARIANTS:
        entry = swaps[name]
        added = {k: apply(v, entry.get(k, [])) for k, v in rows.items()}
        comparison = completion.compare(rows, refs, added)
        folds = [0] * 5
        for key, order in rows.items():
            for picks in refs[key].values():
                before = len(set(picks).intersection(order[15:30]))
                after = len(set(picks).intersection(added[key]))
                folds[supplement.VALIDATION_FOLDS[key]] += after - before
        result[name] = {
            "slots": sum(len(c) // 2 for c in entry.values()),
            "fold_changes": folds,
            **comparison,
        }
    return result


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
