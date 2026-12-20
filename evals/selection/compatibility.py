"""Check whether the same 30 slots can accommodate five independent edits."""

import json
from collections import Counter

from . import completion, mosaic
from .repeatability import _check, development_edits, development_shortlists


def minimum_reviews(edits: list[list[int]], opening: list[int]) -> int:
    """Minimum reviews including the opening if we already knew all the picks.

    We may skip one frame per edit. Skipping two frames is possible together
    exactly when their sets of editors are disjoint. With five editors there
    are at most 32 different sets of editors who have used their allowance.
    """
    _check(opening, len(opening))
    still_needed: dict[int, set[int]] = {}
    for editor, picks in enumerate(edits):
        _check(picks, 10)
        for frame in set(picks).difference(opening):
            still_needed.setdefault(frame, set()).add(editor)

    saved: dict[frozenset[int], int] = {frozenset(): 0}
    for voters in still_needed.values():
        for spent, count in list(saved.items()):
            if spent.isdisjoint(voters):
                combined = spent.union(voters)
                saved[combined] = max(saved.get(combined, 0), count + 1)
    return len(opening) + len(still_needed) - max(saved.values())


def audit() -> dict:
    orders = completion.orders()
    targets = development_edits()
    normal = development_shortlists()
    shuffled = development_shortlists(shuffled=True)
    sheet = mosaic.choices()
    support = [dict(picks=0, found=0) for _ in range(4)]
    unanimous = found = passing = 0
    union_over_budget = needed = 0
    limits = []
    for key, order in orders.items():
        reviewed = set(order[:30])
        others = [normal[key][:10], shuffled[key][:10], sheet[key]["sheet"][:10]]
        original = list(targets[key].values())
        if len(original) != 2:
            raise ValueError("Both original edits are required.")
        edits = original + others
        limits.append(minimum_reviews(edits, order[:15]))
        union_over_budget += len(set(order[:15]).union(*edits)) > 30
        passing += all(len(reviewed.intersection(row)) >= 9 for row in edits)
        common = set.intersection(*map(set, edits))
        unanimous += len(common)
        found += len(reviewed & common)

        # Count support only from the three other editors. The two targets
        # stay separate, even when both picked the same exposure.
        votes = Counter(frame for row in others for frame in row)
        for picks in original:
            losses = 0
            for frame in picks:
                row = support[votes[frame]]
                row["picks"] += 1
                row["found"] += frame in reviewed
                losses += frame not in reviewed and votes[frame] < 2
            needed += max(0, losses - 1)
    return {
        "trips": len(orders),
        "picks_by_other_votes": support,
        "unanimous_frames": unanimous,
        "unanimous_found": found,
        "trips_passing_all_five": passing,
        "trips_needing_more_than_30_for_every_pick": union_over_budget,
        "max_reviews_needed_for_nine_each": max(limits),
        "low_support_misses_needed_for_nine_each": needed,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
