"""Compare fresh edits with the locked reference, without changing its denominator."""

import json
from pathlib import Path

from . import expansion, reserve

ORDERS = ("same", "shuffled")


def repeat_edits() -> dict[str, dict[str, list[int]]]:
    file = Path(__file__).with_name("editor-reserve-repeats.json")
    return json.loads(file.read_text(encoding="utf-8"))


def _check(cells: list[int], size: int) -> None:
    if (
        len(cells) != size
        or len(set(cells)) != size
        or any(type(i) is not int or not 1 <= i <= 100 for i in cells)
    ):
        raise ValueError(f"Expected {size} distinct positions from 1 to 100.")


def compare(
    original: list[int], repeats: dict[str, list[int]], ranks: list[int]
) -> dict:
    """The first ten in each repeat were locked before adding twenty more."""
    _check(original, 10)
    _check(ranks, 10)
    if set(repeats) != set(ORDERS):
        raise ValueError("Both presentation orders are required.")
    picks = set(original)
    found = {i for i, rank in zip(original, ranks, strict=True) if rank <= 30}
    common = picks.copy()
    result = {}
    for key in ORDERS:
        edit = repeats[key]
        _check(edit, 30)
        shared = picks.intersection(edit[:10])
        common &= shared
        hits = len(picks.intersection(edit))
        result[key] = {
            "best_five": len(set(original[:5]).intersection(edit[:5])),
            "shared_ten": len(shared),
            "hits": hits,
            "passed": hits >= 9,
            "app_found_shared": len(found & shared),
            "app_found_other": len(found - shared),
            "app_only": len(found.difference(edit)),
            "repeat_only": hits - len(found.intersection(edit)),
        }
    result["unanimous"] = {"picks": len(common), "app_found": len(found & common)}
    return result


def run() -> dict:
    scores = reserve.run()[reserve.CANDIDATE]["trips"]
    original = expansion.choices(reserve=True)
    repeats = repeat_edits()
    if (
        not scores
        or scores.keys() != original.keys()
        or scores.keys() != repeats.keys()
    ):
        raise ValueError("Incomplete travel study.")
    trips = {
        key: compare(original[key]["primary"], repeats[key], row["ranks"])
        for key, row in scores.items()
    }
    total = {
        group: {
            metric: sum(row[group][metric] for row in trips.values())
            for metric in fields
        }
        for group, fields in next(iter(trips.values())).items()
    }
    return {"total": total, "trips": trips}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
