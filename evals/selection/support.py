"""Separate editor agreement on development photos from the offline app's matches."""

import json
from collections import Counter
from pathlib import Path

from . import repeatability, validation_screen, votes

Panel = tuple[list[int], ...]


def panels() -> tuple[dict[str, Panel], dict[str, Panel]]:
    """First and repeat are the two evaluation edits. Never train on Amsterdam."""
    originals = repeatability.development_edits()
    a = repeatability.development_shortlists()
    b = repeatability.development_shortlists(shuffled=True)
    dev = {
        key: (row["primary"], row["repeat"], a[key], b[key])
        for key, row in originals.items()
        if key != "ams"
    }
    extra = {key: tuple(row.values()) for key, row in votes.training().items()}
    if len(dev) != 141 or len(extra) != 288 or dev.keys() & extra.keys():
        raise ValueError("Expected 141 development and 288 additional training trips.")
    return dev, extra


def targets(panel: Panel, minimum: int | None = None) -> list[list[float]]:
    """Label the 100 frames in digest order. At 30 only long edits vote."""
    if len(panel) != 4 or [len(edit) for edit in panel] not in (
        [10, 10, 30, 30],
        [30, 30, 30, 30],
    ):
        raise ValueError("Expected four edits including the two extended shortlists.")
    if minimum is not None and minimum not in range(1, 5):
        raise ValueError("Choose a threshold of one to four votes.")
    for edit in panel:
        repeatability._check(edit, len(edit))
    result: list[list[float]] = [[] for _ in range(100)]
    for size in (5, 10, 30):
        eligible = [edit for edit in panel if len(edit) >= size]
        counts = Counter(j for edit in eligible for j in edit[:size])
        for j, row in enumerate(result, 1):
            if size < 30 and minimum is not None:
                row.append(float(counts[j] >= minimum))
            else:
                row.append(counts[j] / len(eligible))
    return result


def compare(
    trips: dict[str, Panel], orders: dict[str, list[int]] | None = None
) -> dict:
    """Hold each of the first two edits aside. No vote can support itself."""
    support = Counter()
    found = Counter()
    sizes = Counter()
    results = {}
    for index, editor in enumerate(("primary", "repeat")):
        row = Counter()
        for key, panel in trips.items():
            reference = set(panel[index][:10])
            others = Counter(
                j for i, edit in enumerate(panel) if i != index for j in edit[:10]
            )
            union = set(others)
            sizes[len(union)] += 1
            support.update(others[j] for j in reference)
            matches = len(reference & union)
            row["union_hits"] += matches
            row["union_at_nine"] += matches >= 9
            if orders is not None:
                ranking = orders[key][:30]
                repeatability._check(ranking, 30)
                selected = reference.intersection(ranking)
                found.update(others[j] for j in selected)
                row["app_hits"] += len(selected)
                row["app_at_nine"] += len(selected) >= 9
                # Only a diagnostic. Fill spare slots in ranking order.
                hybrid = list(dict.fromkeys([*union, *ranking]))[:30]
                assisted = len(reference.intersection(hybrid))
                row["filled_hits"] += assisted
                row["filled_at_nine"] += assisted >= 9
        results[editor] = dict(row)
    result = {
        "trips": len(trips),
        "other_votes": [support[i] for i in range(4)],
        "distinct_picks": dict(sorted(sizes.items())),
        "edits": results,
    }
    if orders is not None:
        result["app_found"] = [found[i] for i in range(4)]
    return result


def ranked_shortlists() -> dict[str, list[int]]:
    """Use the precise held-out order even when fewer than 30 slots are needed."""
    app = validation_screen.reference_order()
    file = Path(__file__).with_name("coverage-development-tail.json")
    tail = json.loads(file.read_text(encoding="utf-8"))
    if tail.keys() != app.keys():
        raise ValueError("Expected the same trips as the development comparison.")
    for key, order in app.items():
        repeatability._check(tail[key], 15)
        if set(order[15:30]) != set(tail[key]):
            raise ValueError(f"Different shortlist membership on {key}.")
        order[15:] = tail[key]
    return app


def scene_penalties(
    trips: dict[str, Panel], orders: dict[str, list[int]], tails: dict[str, list[int]]
) -> dict[str, int]:
    """Keep the first 15 fixed and compare the next 15 with and without penalties."""
    if trips.keys() != tails.keys():
        raise ValueError("Expected one new set of 15 per development trip.")
    counts: Counter[str] = Counter()
    for key, panel in trips.items():
        before = orders[key]
        after = before[:15] + tails[key]
        repeatability._check(before, 30)
        repeatability._check(after, 30)
        votes = [set(edit[:10]) for edit in panel]
        unanimous = set.intersection(*votes)
        counts["unanimous"] += len(unanimous)
        counts["unanimous_found"] += len(unanimous.intersection(before))
        gained = set(after).difference(before)
        lost = set(before).difference(after)
        counts["unanimous_gained"] += len(unanimous & gained)
        counts["unanimous_lost"] += len(unanimous & lost)
        for edit in votes[:2]:
            counts["gained"] += len(edit & gained)
            counts["lost"] += len(edit & lost)
            counts["edits_at_nine"] += len(edit.intersection(after)) >= 9
    return dict(counts)


def report() -> dict:
    development, extra = panels()
    orders = ranked_shortlists()
    result = compare(development, orders)
    path = Path(__file__).with_name("coverage-no-penalties.json")
    result["without_scene_penalties"] = scene_penalties(
        development, orders, json.loads(path.read_text(encoding="utf-8"))
    )
    return {
        "development": result,
        "training": compare(extra),
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
