"""Measure how well a score on a pair of pictures predicts a repeated story."""

from __future__ import annotations

from collections import defaultdict
from typing import NamedTuple

from . import stories, story_audit


class Pair(NamedTuple):
    trip: str
    left: int
    right: int


class Counts(NamedTuple):
    wins: int
    ties: int
    comparisons: int

    @property
    def area(self) -> float | None:
        if not self.comparisons:
            return None
        return (self.wins + self.ties / 2) / self.comparisons


def compare(scores: list[tuple[int, bool]]) -> Counts:
    """Count all positive vs negative comparisons, respecting equal scores."""
    values: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for score, repeat in scores:
        values[score][int(repeat)] += 1
    wins = ties = negative = 0
    for value in sorted(values):
        n, p = values[value]
        wins += negative * p
        ties += n * p
        negative += n
    return Counts(wins, ties, negative * (len(scores) - negative))


def references(*, near: bool = False) -> dict[str, dict[Pair, tuple[bool, bool]]]:
    """Recover the same pairs and independent grades as STORIES.md."""
    threshold = 2 if near else 1
    small = story_audit._load("story-votes.json")
    stories.summarize(small)
    shortlists = story_audit._load("story-check.json")
    edits = story_audit._load("story-references.json")
    story_audit.compare(shortlists, edits)
    train = {}
    for trip, (left, right, _, first, second) in small.items():
        for k, (i, j) in enumerate(zip(left, right, strict=True)):
            train[Pair(trip, min(i, j), max(i, j))] = (
                int(first[2 * k]) >= threshold,
                int(second[2 * k]) >= threshold,
            )
    dev = {
        Pair(trip, i, j): (int(a[0]) >= threshold, int(b[0]) >= threshold)
        for trip in shortlists
        for i, j, a, b in shortlists[trip] + edits[trip]
    }
    if len(train) != 5760 or len(dev) != 3788 or small.keys() & edits.keys():
        raise ValueError("Unexpected pair count or overlap between samples.")
    return {"training": train, "development": dev}


def evaluate(
    records: dict[str, list[list[int]]],
    votes: dict[Pair, tuple[bool, bool]],
    measures: tuple[str, ...],
    *,
    allow_subset: bool = False,
) -> dict:
    """One row per annotated pair. Higher ranks suggest a repeat."""
    if (
        len(set(measures)) != len(measures)
        or not measures
        or {"pairs", "annotated"} & set(measures)
    ):
        raise ValueError("Expected distinct measure names.")
    if set(records) != {key.trip for key in votes}:
        raise ValueError("Expected every annotated trip, even if it has no neighbors.")
    rows = {}
    for trip, group in records.items():
        for item in group:
            if len(item) != 2 + len(measures) or any(type(v) is not int for v in item):
                raise ValueError(
                    "Expected two frame numbers and an integer rank for each measure."
                )
            pair = Pair(trip, *item[:2])
            if pair not in votes or pair in rows:
                raise ValueError(f"Unknown or repeated pair on {trip}.")
            rows[pair] = item[2:]
    if not rows:
        raise ValueError("There must be at least one annotated pair.")

    if not allow_subset and rows.keys() != votes.keys():
        raise ValueError("Missing annotated pair.")
    results = {"pairs": len(rows), "annotated": len(votes)}
    for index, name in enumerate(measures):
        ranks = {triple[index] for triple in rows.values()}
        if ranks != set(range(1, len(ranks) + 1)):
            raise ValueError("Each ranking must use consecutive ranks starting at one.")
        output = {}
        for label in ("both", "first", "second"):
            by_trip = defaultdict(list)
            for pair, scores in rows.items():
                a, b = votes[pair]
                repeat = {"first": a, "second": b, "both": a and b}[label]
                by_trip[pair.trip].append((scores[index], repeat))
            individual = [compare(group) for group in by_trip.values()]
            within = Counts(*(sum(v) for v in zip(*individual, strict=True)))
            pooled = [p for group in by_trip.values() for p in group]
            stats = compare(pooled)
            output[label] = {
                "repeats": sum(repeat for _, repeat in pooled),
                "auc": stats.area,
                "comparisons": stats.comparisons,
                "ties": stats.ties,
                "within_auc": within.area,
                "within_comparisons": within.comparisons,
                "within_ties": within.ties,
                "trips_with_comparisons": sum(x.comparisons > 0 for x in individual),
            }
        results[name] = output
    return results
