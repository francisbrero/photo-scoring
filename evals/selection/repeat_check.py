"""Audit already visible choices. See REPEATS.md for the sampling and decision rules."""

from __future__ import annotations

import hashlib
import json
import re
import struct
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np

from . import repeat_calibration, repeatability, seasons

MODES = ("apple-scenes", "apple")
Pair = tuple[int, int]


def sample() -> list[str]:
    trips, _ = seasons.training()

    def draw(trip: str) -> bytes:
        return hashlib.sha256(f"repeat-check-v1/{trip}".encode()).digest()

    return [
        trip
        for group in "hy"
        for trip in sorted((key for key in trips if key.startswith(group)), key=draw)[
            :48
        ]
    ]


@dataclass(frozen=True)
class Review:
    order: list[int]
    candidates: list[Pair]
    above: int

    def flagged(self, count: int) -> list[Pair]:
        result = []
        used: set[int] = set()
        allowed = set(self.order[:count])
        for pair in self.candidates[: self.above]:
            if set(pair) <= allowed and not used.intersection(pair):
                result.append(pair)
                used.update(pair)
                if len(result) == 5:
                    break
        return result

    @property
    def opening(self) -> set[Pair]:
        return set(combinations(sorted(self.order[:5]), 2))


def review(order: list[int], rows: list[list], rule: repeat_calibration.Rule) -> Review:
    """Verify all eligible pairs plus the next pairs needed for sampling."""
    repeatability._check(order, 30)
    if rule.cutoff is None:
        raise ValueError("A qualifying cutoff is required.")
    entries = {}
    intercept, *weights = rule.weights
    width = len(weights)
    for i, j, encoded in rows:
        if (
            type(i) is not int
            or type(j) is not int
            or not 0 <= i < j < len(order)
            or (i, j) in entries
            or not isinstance(encoded, str)
            or not re.fullmatch(r"[a-f0-9]+", encoded)
            or len(encoded) != 4 * width
        ):
            raise ValueError("Expected distinct ranked pairs with encoded cosines.")
        values = struct.unpack(f"<{width}e", bytes.fromhex(encoded))
        if not all(-1 <= v <= 1 for v in values):
            raise ValueError("Invalid pair cosine.")
        entries[i, j] = intercept + sum(
            w * x for w, x in zip(weights, values, strict=True)
        )
    above = sum(v >= rule.cutoff for v in entries.values())
    if len(entries) != max(30, above) or list(entries) != sorted(
        entries, key=lambda pair: (-entries[pair], pair)
    ):
        raise ValueError("Expected the strongest candidates in priority order.")
    candidates = [
        (min(order[i], order[j]), max(order[i], order[j])) for i, j in entries
    ]
    return Review(order, candidates, above)


def draws(methods: dict[str, Review]) -> set[Pair]:
    """Pool both openings and both comparison lists, then fill to 30."""
    result = set()
    for mode in MODES:
        result.update(methods[mode].opening)
        result.update(methods[mode].flagged(30))
    queues = {k: iter(methods[k].candidates) for k in MODES}
    while len(result) < 30:
        for mode in MODES:
            pair = next((p for p in queues[mode] if p not in result), None)
            if pair is None:
                raise ValueError("Missing filler candidate.")
            result.add(pair)
            if len(result) == 30:
                break
    return result


@dataclass(frozen=True)
class Judgment:
    first: int
    second: int
    picks: tuple[int | None, int | None]

    @property
    def agreed(self) -> bool:
        return min(self.first, self.second) > 0


def read_votes(trip: str, values: list[list], pairs: set[Pair]) -> dict[Pair, Judgment]:
    answers = {}
    for a, b, one, two in values:
        if (
            type(a) is not int
            or type(b) is not int
            or not all(
                isinstance(t, str) and re.fullmatch("[012][LRT]", t) for t in (one, two)
            )
        ):
            raise ValueError("Expected a grade and preference from both judges.")
        i, j = pair = min(a, b), max(a, b)
        digest = hashlib.sha256(
            f"repeat-compare-v1/{trip}/{i}/{j}/side".encode()
        ).digest()
        if pair not in pairs or pair in answers or (a > b) != (digest[0] < 128):
            raise ValueError("Incorrect pair or side assignment.")
        first = {"L": a, "R": b, "T": None}[one[1]]
        second = {"L": b, "R": a, "T": None}[two[1]]
        answers[pair] = Judgment(int(one[0]), int(two[0]), (first, second))
    if answers.keys() != pairs:
        raise ValueError("Incomplete pair judgments.")
    return answers


def summary(reviews: list[tuple[Review, dict[Pair, Judgment]]], budget: int) -> dict:
    by_trip = []
    first = second = missed = stronger = near = split = 0
    for selection, answers in reviews:
        flagged = selection.flagged(budget)
        if budget == 5:
            missed += sum(answers[p].agreed for p in selection.opening - set(flagged))
        hits = 0
        for pair in flagged:
            vote = answers[pair]
            lower = max(pair, key=selection.order.index)
            first += vote.first > 0
            second += vote.second > 0
            hits += vote.agreed
            near += vote.first == vote.second == 2
            stronger += vote.picks == (lower, lower)
            split += vote.picks[0] != vote.picks[1]
        by_trip.append((len(flagged), hits))
    cases = np.array(by_trip)
    count, agreed = map(int, cases.sum(axis=0))
    trips = int(np.count_nonzero(cases[:, 0]))
    interval = None
    if count:
        rng = np.random.default_rng(20261221)
        sampled = rng.integers(len(cases), size=(20000, len(cases)))
        n = cases[:, 0][sampled].sum(axis=1)
        v = cases[:, 1][sampled].sum(axis=1)
        interval = np.quantile(v[n > 0] / n[n > 0], [0.025, 0.975]).tolist()
    return dict(
        flags=count,
        trips=trips,
        first=first,
        second=second,
        agreed=agreed,
        both_near=near,
        precision=agreed / count if count else None,
        interval=interval,
        missed_in_five=missed if budget == 5 else None,
        prefer_lower=stronger,
        disagree_on_choice=split,
    )


def qualifies(opening: dict, full: dict) -> bool:
    return (
        full["flags"] >= 100
        and full["trips"] >= 40
        and full["precision"] >= 0.85
        and full["interval"][0] >= 0.80
        and (opening["flags"] < 20 or opening["precision"] >= 0.80)
    )


def replay() -> dict:
    saved = json.loads(Path(__file__).with_name("repeat-votes.json").read_text())
    trips = sample()
    if set(trips) != saved.keys() or len(trips) != 96:
        raise ValueError("Incorrect contributors.")
    rules = repeat_calibration.replay()
    reviews = {k: [] for k in MODES}
    grades = []
    for trip in trips:
        d = saved[trip]
        models = {k: review(*d[k], rules[k]) for k in MODES}
        answers = read_votes(trip, d["votes"], draws(models))
        grades.extend(answers.values())
        for k in MODES:
            reviews[k].append((models[k], answers))
    result = dict(
        pairs=len(grades),
        agree_on_grade=sum(v.first == v.second for v in grades),
        agree_on_repeat=sum((v.first > 0) == (v.second > 0) for v in grades),
        agree_on_choice=sum(v.picks[0] == v.picks[1] for v in grades),
    )
    for k in MODES:
        opening, full = (summary(reviews[k], n) for n in (5, 30))
        result[k] = dict(opening=opening, full=full, eligible=qualifies(opening, full))
    return result


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
