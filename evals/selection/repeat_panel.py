"""How much can the choice of reference edit change the apparent recall?"""

import json
from collections import Counter
from pathlib import Path
from statistics import median

from . import miss_audit, reliability, support, validation_screen

Shortlist = frozenset[int]
Run = tuple[Shortlist, ...]


def distribution(trips: list[list[int]], threshold: int) -> dict:
    """Count all equally likely draws of one answer per trip, including ties."""
    if not trips or any(not row for row in trips):
        raise ValueError("Each trip needs at least one edit.")
    outcomes = Counter({0: 1})
    for trip in trips:
        combined = Counter()
        for value, count in Counter(trip).items():
            for previous, draws in outcomes.items():
                combined[previous + value] += count * draws
        outcomes = combined

    total = sum(outcomes.values())
    success = sum(count for n, count in outcomes.items() if n >= threshold)

    def percentile(numerator: int) -> int:
        cumulative = 0
        for n in sorted(outcomes):
            cumulative += outcomes[n]
            if 40 * cumulative >= numerator * total:
                return n
        raise AssertionError("Invalid percentile.")

    return {
        "draws": total,
        "successes": success,
        "probability": success / total,
        "mean": sum(n * count for n, count in outcomes.items()) / total,
        "range": [min(outcomes), max(outcomes)],
        "central_95": [percentile(1), percentile(39)],
        "histogram": dict(sorted(outcomes.items())),
    }


def _scores(choices: Shortlist, votes: list[Shortlist]) -> tuple[int, ...]:
    hits = [len(choices & row) for row in votes]
    return (
        sum(hits),
        sum(n >= 9 for n in hits),
        int(min(hits) >= 9),
        len(choices.intersection(frozenset.union(*votes))),
        len(choices.intersection(frozenset.intersection(*votes))),
    )


def summarize(
    budget: int, control: Run, alternatives: set[Run], refs: list[list[Shortlist]]
) -> dict:
    """Use a single decision across all reference edits of any given trip."""
    runs = [control, *alternatives.difference({control})]
    if budget not in (5, 10, 30) or any(len(run) != len(refs) for run in runs):
        raise ValueError("Check the budget and number of trips.")
    if any(len(row) != budget for run in runs for row in run):
        raise ValueError("All decisions must respect the same review budget.")
    if not refs or any(
        not panel or any(len(vote) != min(10, budget) for vote in panel)
        for panel in refs
    ):
        raise ValueError("The reference edit must match the budget.")

    stats = ("hits", "at_nine", "all_pass", "different", "unanimous")
    if budget != 30:
        stats = ("hits",)
    totals = [Counter() for _ in runs]
    oracle, union = Counter(), Counter()
    costs = []
    missed, unrecovered = Counter(), Counter()
    observations = []
    for i, panel in enumerate(refs):
        sets = [run[i] for run in runs]
        pool = frozenset.union(*sets)
        costs.append(len(pool))
        table = [_scores(row, panel) for row in sets]
        for j, name in enumerate(stats):
            for counts, row in zip(totals, table, strict=True):
                counts[name] += row[j]
            oracle[name] += max(row[j] for row in table)

        if budget == 30:
            frequency = Counter(pick for edit in panel for pick in edit)
            # If this fails, an unrestricted union is no longer a 30-slot bound
            # that can be attained by one common shortlist.
            if len(frequency) > budget:
                raise ValueError("The union of references exceeds the budget.")
            missed.update(frequency[pick] for pick in frequency.keys() - sets[0])
            unrecovered.update(frequency[pick] for pick in frequency.keys() - pool)
            union.update(dict(zip(stats, _scores(pool, panel), strict=True)))
            observations.append([len(sets[0] & edit) for edit in panel])

    result = {
        "decisions": len(runs),
        "app": dict(totals[0]),
        "range": {
            name: [min(row[name] for row in totals), max(row[name] for row in totals)]
            for name in stats
        },
        "best_per_trip": dict(oracle),
    }
    if budget == 30:
        result.update(
            app_missed_by_votes=dict(sorted(missed.items())),
            all_missed_by_votes=dict(sorted(unrecovered.items())),
            pool_cost=[min(costs), median(costs), max(costs), sum(costs)],
            best_from_pool=dict(union),
            hits=distribution(observations, 9 * len(refs)),
            passing=distribution(
                [[int(n >= 9) for n in trip] for trip in observations], len(refs)
            ),
        )
    return result


def replay() -> dict:
    edits, _ = reliability.study(reliability.ORDERS)
    for panel in edits.values():
        reliability._check_panel(panel)
    ranking = support.ranked_shortlists()
    budgets = (5, 10, 30)
    proposals: dict[int, set[Run]] = {n: set() for n in budgets}
    count = 0
    for study in miss_audit.STUDIES:
        path = Path(__file__).with_name(f"{study}-orders.json")
        runs = json.loads(path.read_text(encoding="utf-8"))
        validation_screen.compare_experiments(runs)
        for rows in runs.values():
            count += 1
            for n in (5, 10):
                proposals[n].add(tuple(frozenset(rows[k][0][:n]) for k in edits))
            proposals[30].add(
                tuple(frozenset(ranking[k][:15] + rows[k][1]) for k in edits)
            )

    result = {"runs": count, "trips": len(edits)}
    for n in budgets:
        control = tuple(frozenset(ranking[key][:n]) for key in edits)
        refs = [
            [frozenset(row[: min(n, 10)]) for row in panel] for panel in edits.values()
        ]
        result[str(n)] = summarize(n, control, proposals[n], refs)
    return result


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
