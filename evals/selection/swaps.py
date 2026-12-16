"""How many missed picks could a perfect choice among similar frames restore?

This hindsight diagnostic reads independent decisions. It must never supply an
order to the product. Each swap consumes one non-keeper slot on the original
shortlist. Existing exact hits stay put and replacements cannot be chained.
"""

import argparse
import json
from pathlib import Path

from photo_score.storage.cache import Cache
from photo_score.triage.comparison import saved_scores
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.selection import visual_groups

from .neighbors import REFERENCE, visual_similarity
from .public import answers, inputs

THRESHOLDS = (0.90, 0.85, 0.80)


def maximum_swaps(options: list[list[int]]) -> int:
    """Maximum bipartite matching of missed keepers to replaceable slots."""
    owner: dict[int, int] = {}

    def place(keeper: int, tried: set[int]) -> bool:
        # Move an earlier keeper if its slot is the only one this keeper fits.
        for slot in options[keeper]:
            if slot in tried:
                continue
            tried.add(slot)
            if slot not in owner or place(owner[slot], tried):
                owner[slot] = keeper
                return True
        return False

    for index in range(len(options)):
        place(index, set())
    return len(owner)


def diagnose(
    ids: list[str], picks: list[str], order: list[str], groups: list[list[str]], pairs
) -> dict:
    report = evaluate_keepers(ids, picks, order)
    if report.unscored or report.passed is None or pairs.shape != (len(ids), len(ids)):
        raise ValueError("Expected complete predictions, similarities and choices.")
    index = {key: i for i, key in enumerate(ids)}
    selected = order[: report.budget]
    keepers = set(picks)
    slots = [key for key in selected if key not in keepers]
    missed = report.missed_ids
    group = {key: i for i, members in enumerate(groups) for key in members}
    strict = [[index[s] for s in slots if group[s] == group[m]] for m in missed]

    def eligible(key: str, candidates: list[str], threshold: float) -> list[int]:
        return [
            index[s] for s in candidates if pairs[index[key], index[s]] >= threshold
        ]

    return {
        "budget": report.budget,
        "picks": report.keeper_count,
        "hits": report.hits,
        "needed": report.needed_hits,
        "misses_with_neighbor": sum(bool(eligible(m, selected, 0.85)) for m in missed),
        "swaps": {
            "detected_group": maximum_swaps(strict),
            **{
                f"{t:.2f}": maximum_swaps([eligible(m, slots, t) for m in missed])
                for t in THRESHOLDS
            },
        },
    }


def run(root: Path, study: str) -> dict:
    sources = inputs(root, study)
    if not (root / "eval.db").is_file():
        raise ValueError("Cache Quick, Curator and Apple Vision reviews first.")
    cache = Cache(root / "eval.db")
    references = answers(root, study)
    results = {}
    for name, records in sources.items():
        photos = sorted(records, key=lambda p: p.image_id)
        ids = [p.image_id for p in photos]
        scores = dict(saved_scores(photos, cache))
        groups = visual_groups(photos, cache)
        pairs = visual_similarity(photos, cache)
        results[name] = {}
        for method in (REFERENCE, "Apple Vision", "Curator", "Quick · Portfolio"):
            if method not in scores:
                raise ValueError(f"Missing complete scores for {method}.")
            order = sorted(ids, key=scores[method].get, reverse=True)
            results[name][method] = diagnose(
                ids, references[name], order, groups, pairs
            )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument(
        "--study",
        choices=(
            "shoots",
            "landscapes",
            "assignments",
            "confirmation",
            "neighbors",
            "holdout",
            "bursts",
            "burst-dev",
            "frames",
        ),
        required=True,
    )
    args = parser.parse_args()
    print(json.dumps(run(args.data, args.study), indent=2))
