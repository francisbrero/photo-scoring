"""Necessary review slots for any nonnegative weighted average of given orders.

Hindsight diagnostic only. This reads the answers and never returns a ranking.
"""

import argparse
import json
from fractions import Fraction
from itertools import combinations, combinations_with_replacement
from math import comb
from pathlib import Path

from evals.shoots.projects import SHEET_STUDIES
from photo_score.inference.quick import QuickClient
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.comparison import cached_reviews, saved_scores
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import ratings_from_reviews
from photo_score.triage.selection import prioritize_groups, visual_groups

from .public import answers, inputs
from .ranking import rank_collections

METHODS = (
    "Apple Vision",
    "Travel highlights",
    "Curator",
    "Apple Vision + Curator",
    "Quick · Portfolio",
    "Quick · Standout",
    "Technical quality",
)
Point = tuple[int, ...]


def strictly_better(a: Point, b: Point, target: Point) -> bool:
    """Can t*a + (1-t)*b outrank target strictly in every coordinate?"""
    lo, hi = 0, 1
    for x, y, z in zip(a, b, target, strict=True):
        if x < z and y < z:
            continue
        if x >= z and y >= z:
            return False
        boundary = Fraction(z - y, x - y)
        if x < y:
            lo = max(lo, boundary)
        else:
            hi = min(hi, boundary)
        if lo >= hi:
            return False
    return True


def _pair_count(remaining: list[Point], chosen: tuple[Point, ...]) -> int:
    """Count disjoint pairs, each forcing at least one more review."""
    used = set()
    for i, a in enumerate(remaining):
        if i in used:
            continue
        for j in range(i + 1, len(remaining)):
            if j in used:
                continue
            if any(strictly_better(a, remaining[j], keeper) for keeper in chosen):
                used.update((i, j))
                break
    return len(used) // 2


def required_slots(orders: list[list[str]], picks: list[str], needed: int) -> dict:
    """Bound the cost from below, even if the weights are chosen in hindsight."""
    if not orders or not 1 <= needed <= len(picks) or len(set(picks)) != len(picks):
        raise ValueError("Supply rankings, distinct picks and a valid target.")
    ids = set(orders[0])
    if not set(picks) <= ids or any(
        len(order) != len(ids) or set(order) != ids for order in orders
    ):
        raise ValueError("Each ranking must contain the same complete collection.")
    if comb(len(picks), needed) > 10_000:
        raise ValueError("This diagnostic enumerates small sets of keepers only.")

    rows: dict[str, list[int]] = {key: [] for key in ids}
    for order in orders:
        for i, key in enumerate(order):
            rows[key].append(i)
    keepers = [tuple(rows[key]) for key in sorted(picks)]
    others = [tuple(rows[key]) for key in sorted(ids.difference(picks))]
    # A non-keeper ahead of an average of two keepers must precede at
    # least one of them. Negating ranks lets us reuse the strict inequality.
    negated = [tuple(-x for x in point) for point in others]
    forced = {}
    for pair in combinations_with_replacement(keepers, 2):
        a, b = [tuple(-x for x in point) for point in pair]
        forced[pair] = {
            i for i, row in enumerate(negated) if strictly_better(a, b, row)
        }

    singles = bound = len(ids)
    for chosen in combinations(keepers, needed):
        must = set().union(
            *(forced[pair] for pair in combinations_with_replacement(chosen, 2))
        )
        cost = needed + len(must)
        singles = min(singles, cost)
        if cost < bound:
            remaining = [row for i, row in enumerate(others) if i not in must]
            bound = min(bound, cost + _pair_count(remaining, chosen))
    return {"singles": singles, "with_pairs": bound}


def analyze(photos: list[ImageRecord], cache: Cache, picks: list[str]) -> dict:
    """Use complete saved ratings only, excluding any unrequested models."""
    ids = sorted(p.image_id for p in photos)
    scores = dict(saved_scores(photos, cache))
    reviews = cached_reviews(photos, cache, QuickClient)
    if not reviews or not set(METHODS) <= scores.keys():
        raise ValueError(
            "Cache complete Quick, Apple Vision scenes and Curator results."
        )
    plain = [sorted(ids, key=scores[name].get, reverse=True) for name in METHODS]
    stacks = visual_groups(photos, cache)
    grouped = [prioritize_groups(order, stacks)[0] for order in plain]
    report = evaluate_keepers(ids, picks, plain[0])
    budget, needed = report.budget, report.needed_hits
    keep = set(picks)
    slider = [0, 0]
    for weight in range(101):
        ratings = ratings_from_reviews(reviews, "portfolio", weight)
        order = sorted(ids, key=ratings.get, reverse=True)
        for i, ranking in enumerate((order, prioritize_groups(order, stacks)[0])):
            slider[i] = max(slider[i], len(keep.intersection(ranking[:budget])))
    return {
        "photos": len(ids),
        "keepers": len(picks),
        "budget": budget,
        "needed": needed,
        "best_slider": slider[0],
        "best_grouped_slider": slider[1],
        "plain": required_slots(plain, picks, needed),
        "both": required_slots(plain + grouped, picks, needed),
    }


def run(root: Path, study: str, *, score: bool = False) -> dict:
    data = inputs(root, study)
    if score:
        for backend, criterion in (
            ("quick", "portfolio"),
            ("apple-highlights", "keepers"),
            ("curator", "keepers"),
        ):
            rank_collections(root, data.items(), backend, criterion)
    if not (root / "eval.db").is_file():
        raise ValueError("Run with --score to fill the offline cache first.")
    cache = Cache(root / "eval.db")
    labels = answers(root, study)
    return {name: analyze(photos, cache, labels[name]) for name, photos in data.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--study", required=True, choices=SHEET_STUDIES)
    parser.add_argument(
        "--score", action="store_true", help="Fill missing offline rankings."
    )
    args = parser.parse_args()
    print(json.dumps(run(args.root, args.study, score=args.score), indent=2))
