"""Check a development ranking against the 0.6.7 criteria without opening test trips."""

import argparse
import json
from pathlib import Path

from . import context_audit, opening, repeatability, supplement

EDITORS = ("primary", "repeat")
BUDGETS = (5, 10, 30)


def reference_order() -> dict[str, list[int]]:
    """Only membership matters beyond ten. Positions 16–30 are in the old order."""
    initial = opening.orders()
    earlier, changes = context_audit.load_changes()
    result = {}
    for key, order in earlier.items():
        first = initial[key][1]
        if set(first) != set(order[:15]):
            raise ValueError(f"The original opening changed on {key}.")
        result[key] = first + context_audit.apply(
            order, changes["coverage"].get(key, [])
        )
    return result


def compare(candidate: dict[str, list[int]]) -> dict:
    """Compare exact frames independently at each budget and on both edits."""
    return _compare(candidate, reference_order(), repeatability.development_edits())


def _compare(candidate: dict, control: dict, edits: dict) -> dict:
    if (
        not isinstance(candidate, dict)
        or candidate.keys() != control.keys()
        or candidate.keys() != edits.keys()
    ):
        raise ValueError("Provide all 142 development trips and no other trips.")
    for row in candidate.values():
        repeatability._check(row, 30)

    results = {}
    for n in BUDGETS:
        by_editor = dict.fromkeys(EDITORS, 0)
        by_fold = [0] * 5
        changed = gained = lost = passed = both = 0
        for key, row in candidate.items():
            before, after = set(control[key][:n]), set(row[:n])
            changed += len(after - before)
            passing = 0
            for name in EDITORS:
                selected = set(edits[key][name][:n])
                hits = len(selected & after)
                gained += len(selected & (after - before))
                lost += len(selected & (before - after))
                by_editor[name] += hits
                by_fold[supplement.VALIDATION_FOLDS[key]] += hits
                passing += hits >= 9
            passed += passing
            both += passing == len(EDITORS)
        results[str(n)] = {
            "hits": sum(by_editor.values()),
            "choices": len(control) * len(EDITORS) * min(n, 10),
            "by_editor": by_editor,
            "by_fold": by_fold,
            "slots_replaced": changed,
            "gained": gained,
            "lost": lost,
        }
        if n == 30:
            results["30"].update(edits_at_nine=passed, trips_both_at_nine=both)

    five, ten, thirty = (results[str(n)] for n in BUDGETS)
    short = (
        five["hits"] >= 686
        and five["by_editor"]["primary"] > 329
        and five["by_editor"]["repeat"] > 328
        and ten["hits"] >= 1419
        and thirty["slots_replaced"] == 0
    )
    full = (
        thirty["hits"] >= 2467
        and thirty["by_editor"]["primary"] > 1216
        and thirty["by_editor"]["repeat"] > 1194
        and thirty["edits_at_nine"] >= 155
        and thirty["trips_both_at_nine"] >= 53
        and five["hits"] >= 657
        and ten["hits"] >= 1419
    )
    return {
        "budgets": results,
        "passes_short_screen": short,
        "passes_full_screen": full,
    }


def compare_orders(orders: dict) -> dict:
    """Test a new opening and a replacement second fifteen independently."""
    return _compare_orders(orders, reference_order(), repeatability.development_edits())


def _compare_orders(orders: dict, original: dict, edits: dict) -> dict:
    if not isinstance(orders, dict) or orders.keys() != original.keys():
        raise ValueError("Expected exactly the 142 development trips.")
    short, full = {}, {}
    for key, pair in orders.items():
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("Expected an opening and a second fifteen per trip.")
        first, last = pair
        repeatability._check(first, 10)
        repeatability._check(last, 15)
        control = original[key]
        if not set(first).issubset(control):
            raise ValueError(f"Opening changed the 30-photo set on {key}.")
        short[key] = first + [i for i in control if i not in first]
        full[key] = control[:15] + last
    return {
        "opening": _compare(short, original, edits),
        "coverage": _compare(full, original, edits),
    }


def compare_experiments(runs: dict) -> dict:
    """Compare two independent decisions for each named development run."""
    if (
        not isinstance(runs, dict)
        or not runs
        or not all(isinstance(key, str) and key.strip() for key in runs)
    ):
        raise ValueError("Expected a mapping of experiment names to rankings.")
    # Use one snapshot for the whole batch. Never reload either edit between
    # the two budgets or between individual candidate rankings.
    original = reference_order()
    edits = repeatability.development_edits()
    return {
        key: _compare_orders(orders, original, edits) for key, orders in runs.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "candidate",
        type=Path,
        nargs="?",
        help="JSON with 30 one-based photo numbers per development trip. "
        "Without a file, check the released reference counts.",
    )
    parser.add_argument(
        "--paired",
        action="store_true",
        help="Read named opening and coverage comparisons from a single file.",
    )
    args = parser.parse_args()
    path = args.candidate
    if args.paired and path is None:
        parser.error("--paired requires a file with named experiments.")
    ranking = (
        json.loads(path.read_text(encoding="utf-8")) if path else reference_order()
    )
    summarize = compare_experiments if args.paired else compare
    print(json.dumps(summarize(ranking), indent=2))
