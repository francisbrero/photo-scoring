"""Replay the two blind reference edits on the prespecified highlight pilot."""

import hashlib
import json
from pathlib import Path

from . import votes

METHODS = ("app", "base", "adapter")


def pilot() -> dict:
    """Hold the choice of 32 albums independent of both rankings and edits."""
    albums = votes.training()

    def priority(key: str) -> bytes:
        return hashlib.sha256(f"cover-study-v1/{key}".encode()).digest()

    return {key: albums[key] for key in sorted(albums, key=priority)[:32]}


def qualifies(hits: int, total: int, gained: int, missed: int) -> bool:
    """At least half the picks, or at least 40% of the app's misses."""
    return 2 * hits >= total or (missed > 0 and 5 * gained >= 2 * missed)


def _check(values: list[int], length: int) -> None:
    if (
        len(values) != length
        or any(type(i) is not int or i < 1 or i > 100 for i in values)
        or len(set(values)) != length
    ):
        raise ValueError(f"Expected {length} distinct one-based photo numbers.")


def evaluate(orders: dict, references: dict) -> dict:
    """Charge each method its own full prefix on each trip."""
    if not orders or orders.keys() != references.keys():
        raise ValueError("The rankings must cover exactly the pilot albums.")
    for key, rankings in orders.items():
        if set(rankings) != set(METHODS):
            raise ValueError("Expected the app, the base model and the adapter.")
        for row in rankings.values():
            _check(row, 100)
        for editor in ("first", "second"):
            _check(references[key][editor], 30)

    results = {}
    for budget in (5, 10, 30):
        per_edit = min(10, budget)
        total = len(orders) * 2 * per_edit
        rows = {}
        for name in METHODS:
            gained = lost = passed = both = 0
            counts = [0, 0]
            changes = []
            for key, edits in references.items():
                current = set(orders[key][name][:budget])
                control = set(orders[key]["app"][:budget])
                delta = trip_passes = 0
                for i, editor in enumerate(("first", "second")):
                    selected = set(edits[editor][:per_edit])
                    before = control & selected
                    after = current & selected
                    counts[i] += len(after)
                    gained += len(after - before)
                    lost += len(before - after)
                    delta += len(after) - len(before)
                    trip_passes += len(after) >= 9
                changes.append(delta)
                passed += trip_passes
                both += trip_passes == 2

            hits = sum(counts)
            missed = total - hits + gained - lost
            row = {
                "hits": hits,
                "edit": counts,
                "denom": total,
                "gain": gained,
                "lost": lost,
                "missed": missed,
                "improved": sum(n > 0 for n in changes),
                "worse": sum(n < 0 for n in changes),
                "tied": changes.count(0),
                "changes": changes,
            }
            if budget == 30:
                row.update(passes=passed, both=both)
                if name != "app":
                    row["qualifies"] = qualifies(hits, total, gained, missed)
            rows[name] = row
        results[str(budget)] = rows
    return results


def replay() -> dict:
    path = Path(__file__).with_name("highlight-pilot.json")
    return evaluate(json.loads(path.read_text(encoding="utf-8")), pilot())


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
