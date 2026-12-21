"""Audit which of two frames a blind reviewer would keep. See CUT.md."""

import hashlib
import itertools
import json
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from . import repeatability, story_audit, support


class Decision(NamedTuple):
    trip: str
    i: int
    j: int
    grades: tuple[int, int]
    keep: tuple[int | None, int | None]

    @property
    def agreed(self) -> int | None:
        a, b = self.keep
        return a if a == b else None


def decode(trip: str, i: int, j: int, a: str, b: str, *, additional: bool) -> Decision:
    """The stored answers are as seen. Pair IDs use ascending frame numbers."""
    if not 1 <= i < j <= 100:
        raise ValueError("Invalid pair.")
    if any(len(s) != 2 or s[0] not in "012" or s[1] not in "LRT" for s in (a, b)):
        raise ValueError("Invalid grade or choice.")
    source = "reference" if additional else "story"
    name = f"{source}-test/v1/{trip}/{i}/{j}/side"
    flipped = hashlib.sha256(name.encode()).digest()[0] < 128
    left, right = (j, i) if flipped else (i, j)

    def preferred(code: str, lft: int, rgt: int) -> int | None:
        return {"T": None, "L": lft, "R": rgt}[code[1]]

    return Decision(
        trip,
        i,
        j,
        (int(a[0]), int(b[0])),
        (preferred(a, left, right), preferred(b, right, left)),
    )


def decisions() -> list[Decision]:
    pairs = story_audit._load("story-check.json")
    extra = story_audit._load("story-references.json")
    story_audit.compare(pairs, extra)
    return [
        decode(key, *row, additional=extra_rows)
        for data, extra_rows in [(pairs, False), (extra, True)]
        for key in data
        for row in data[key]
    ]


def order() -> dict[str, list[int]]:
    short = support.ranked_shortlists()
    tail = json.loads(Path(__file__).with_name("cut-after-30.json").read_text())
    if short.keys() != tail.keys():
        raise ValueError("Unexpected trips.")
    result = {}
    for key, start in short.items():
        result[key] = start + tail[key]
        repeatability._check(result[key], 100)
    return result


def summarize(rows: list[Decision], app: dict[str, list[int]], edits: dict) -> dict:
    counts = {
        "pairs": len(rows),
        "graded_differently": 0,
        "both_repeat": 0,
        "both_near": 0,
        "non_ties": 0,
        "votes_for_higher": 0,
        "same_choice": 0,
        "same_higher": 0,
        "two_ties": 0,
        "different_choice": 0,
        "one_tie": 0,
    }
    selected = dict(both=0, preferred=0, other=0, neither=0)
    by_edit = {
        f"{name}-{limit}": dict(
            both=0,
            higher=0,
            lower=0,
            neither=0,
            preferred=0,
            other=0,
            both_right=0,
            both_wrong=0,
            app_only=0,
            reviewers_only=0,
        )
        for name in ("primary", "repeat")
        for limit in (5, 10)
    }
    for pair in rows:
        key = pair.trip
        hi, lo = sorted((pair.i, pair.j), key=app[key].index)
        a, b = pair.grades
        counts["graded_differently"] += a != b
        counts["both_repeat"] += min(a, b) > 0
        counts["both_near"] += min(a, b) == 2
        counts["non_ties"] += sum(choice is not None for choice in pair.keep)
        counts["votes_for_higher"] += pair.keep.count(hi)
        if pair.agreed is not None:
            counts["same_choice"] += 1
            counts["same_higher"] += pair.agreed == hi
            kept = {hi, lo}.intersection(app[key][:30])
            if len(kept) == 1:
                selected["preferred" if pair.agreed in kept else "other"] += 1
            else:
                selected["both" if kept else "neither"] += 1
        elif pair.keep.count(None) == 2:
            counts["two_ties"] += 1
        elif None in pair.keep:
            counts["one_tie"] += 1
        else:
            counts["different_choice"] += 1

        for name, limit in itertools.product(("primary", "repeat"), (5, 10)):
            summary = by_edit[f"{name}-{limit}"]
            chosen = {hi, lo}.intersection(edits[key][name][:limit])
            if len(chosen) == 1:
                summary["higher" if hi in chosen else "lower"] += 1
                if pair.agreed is not None:
                    preferred = pair.agreed in chosen
                    summary["preferred" if preferred else "other"] += 1
                    if hi in chosen:
                        summary["both_right" if preferred else "app_only"] += 1
                    else:
                        summary["reviewers_only" if preferred else "both_wrong"] += 1
            else:
                summary["both" if chosen else "neither"] += 1

    return {**counts, "app_30_on_agreement": selected, "edit": by_edit}


def replay() -> dict:
    app = order()
    edits = repeatability.development_edits()
    sets = {"app": app, **story_audit.references()}
    rows = decisions()
    groups = defaultdict(list)
    for pair in rows:
        groups["all"].append(pair)
        for name, opening in sets.items():
            first = opening[pair.trip][:5]
            if pair.i in first and pair.j in first:
                groups[name].append(pair)
                if name == "app" and min(pair.grades) > 0:
                    groups["app_repeat"].append(pair)
                    if min(pair.grades) == 2:
                        groups["app_near"].append(pair)
    if len(rows) != 3788 or any(len(groups[name]) != 1420 for name in sets):
        raise ValueError("Unexpected number of pairs.")
    return {name: summarize(group, app, edits) for name, group in groups.items()}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
