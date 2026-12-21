"""Audit recurring misses using frozen development decisions. No test photographs."""

import argparse
import json
from collections import Counter
from statistics import median

from . import frozen_inputs, repeatability, support, validation_screen

STUDIES = (
    "adapt budget completion contact contrast detail ensemble five language "
    "marginal memory modulation nested pair pool preferences reasons "
    "representatives story substitutes support vote vote-pilot"
).split()
ADDITIONAL = (
    "attention captions changed-areas changed-areas-sets composition cutoff "
    "cutoff-sets depth detail-network display evidence facility finalists gaze "
    "halves landmarks lens nine nine-sets order-average rank-fusion "
    "rank-fusion-sets regions regions-sets regret rescue scale-detail scene-tree "
    "seasons set-probability sources sources-sets stability stability-sets "
    "subjects transfer"
).split()
Decision = tuple[int, ...]
Reference = tuple[set[int], set[int]]


def summarize(
    budget: int,
    control: tuple[Decision, ...],
    refs: list[Reference],
    studies: list[set[tuple[Decision, ...]]],
    unanimous: list[set[int]],
) -> dict:
    """Only allow both editors to benefit from the same decision on a trip."""
    totals = Counter()
    histogram = Counter()
    union_sizes = []
    distinct = {control}
    for runs in studies:
        distinct.update(runs)
    best = max(
        sum(
            len(ref.intersection(row))
            for pair, row in zip(refs, run, strict=True)
            for ref in pair
        )
        for run in distinct
    )
    for i, (baseline, pair, agreed) in enumerate(
        zip(control, refs, unanimous, strict=True)
    ):
        choices = {run[i] for run in distinct}
        pool = set().union(*choices)
        union_sizes.append(len(pool))
        # Count each file just once, however many entries recover a choice.
        counts = Counter()
        for runs in studies:
            counts.update(set().union(*(run[i] for run in runs)))
        a, b = pair
        missed = (a | b) - set(baseline)
        totals["distinct_misses"] += len(missed)
        totals["distinct_unrecovered"] += len(missed - pool)
        for name, shared in (("both", a & b), ("four", agreed)):
            totals[name + "_missed"] += len(missed & shared)
            totals[name + "_unrecovered"] += len(shared - pool)
        for ref in pair:
            totals["choices"] += len(ref)
            totals["released"] += len(ref.intersection(baseline))
            totals["union_hits"] += len(pool & ref)
            histogram.update(counts[x] for x in ref.difference(baseline))

        scores = [
            (len(a.intersection(row)), len(b.intersection(row))) for row in choices
        ]
        totals["best_by_trip"] += max(map(sum, scores))
        if budget == 30:
            totals["same_run_passes"] += max(
                int(x >= 9) + int(y >= 9) for x, y in scores
            )
            totals["independent_passes"] += sum(
                max(values) >= 9 for values in zip(*scores, strict=True)
            )
            totals["both_pass"] += any(min(p) >= 9 for p in scores)
            totals["union_passes"] += sum(len(pool & ref) >= 9 for ref in pair)
            totals["union_both"] += all(len(pool & ref) >= 9 for ref in pair)
    return {
        "distinct_decisions": len(distinct),
        "best_one_run": best,
        "counts": dict(totals),
        "misses_by_files_recovering": dict(sorted(histogram.items())),
        "union_slots": {
            "total": sum(union_sizes),
            "minimum": min(union_sizes),
            "median": median(union_sizes),
            "maximum": max(union_sizes),
        },
    }


def replay(*, all_frozen: bool = False) -> dict:
    """Reconstruct two independent budgets for each run and verify the screens."""
    frozen_inputs.verify()
    app = support.ranked_shortlists()
    refs = repeatability.development_edits()
    panel, _ = support.panels()
    candidates = {5: [], 30: []}
    sizes = {}
    qualified = []
    studies = sorted(STUDIES + ADDITIONAL) if all_frozen else STUDIES
    for study in studies:
        runs = json.loads(frozen_inputs.read(f"{study}-orders.json"))
        results = validation_screen.compare_experiments(runs)
        sizes[study] = len(runs)
        openings, sets = set(), set()
        for name, rows in runs.items():
            entry = results[name]
            if (
                entry["opening"]["passes_short_screen"]
                or entry["coverage"]["passes_full_screen"]
            ):
                qualified.append([study, name])
            openings.add(tuple(tuple(sorted(rows[k][0][:5])) for k in app))
            sets.add(tuple(tuple(sorted(app[k][:15] + rows[k][1])) for k in app))
        candidates[5].append(openings)
        candidates[30].append(sets)

    result = {"runs": sizes, "qualified": qualified}
    for budget, groups in candidates.items():
        limit = min(budget, 10)
        before = tuple(tuple(sorted(row[:budget])) for row in app.values())
        votes = [
            (set(refs[k]["primary"][:limit]), set(refs[k]["repeat"][:limit]))
            for k in app
        ]
        agreed = [
            set.intersection(*(set(r[:limit]) for r in panel[k]))
            if k in panel
            else set()
            for k in app
        ]
        result[str(budget)] = summarize(budget, before, votes, groups, agreed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all-frozen",
        action="store_true",
        help="Include all 59 archived comparisons on the same development trips.",
    )
    print(json.dumps(replay(all_frozen=parser.parse_args().all_frozen), indent=2))
