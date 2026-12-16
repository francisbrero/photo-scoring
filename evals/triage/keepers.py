"""Vary the review budget while keeping the AI editor's choices fixed."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from photo_score.triage.keepers import KeeperReport, evaluate_keepers
from photo_score.triage.local import CRITERIA

from .curator import compare_saved
from .dataset import HERE, SPLITS
from .metrics import read_scores, summarize

METHODS = {
    "Estimates": "quick-v3",
    "Local AI": "qwen-v5",
    "Qwen aesthetics": "unblended-v5",
}
BUDGETS = (10, 20, 30, 50, 70, 80)


def saved_reports(
    folder: Path = HERE / "results",
    *,
    split: str = "holdout",
    criteria: str = "portfolio",
    keepers: int = 20,
    review: Sequence[int] = BUDGETS,
) -> dict[str, list[KeeperReport]]:
    """Reproduce the full ordered lists, including the benchmark's tie rules."""
    if not 1 <= keepers <= 100:
        raise ValueError("Choose a keeper percentage from 1 to 100.")
    if not review or any(p < 0 or p > 100 for p in review):
        raise ValueError("Choose review percentages from 0 to 100.")

    reports = {}
    for label, method in {**METHODS, "Curator": None}.items():
        if method is None:
            row = compare_saved(folder, split, criteria)
        else:
            scores = read_scores(folder / f"{method}-{split}.tsv")
            row = summarize(scores, split, 100)[criteria]
        # The ideal order comes exclusively from the frozen reference table.
        inputs = row["ideal"]
        fixed = inputs[: max(1, len(inputs) * keepers // 100)]
        reports[label] = [
            evaluate_keepers(
                inputs, fixed, row["picks"], reviewed=len(inputs) * p // 100
            )
            for p in review
        ]
    return reports


def table(reports: dict[str, list[KeeperReport]]) -> str:
    def percent(value: float | None) -> str:
        return "—" if value is None else f"{value:.1%}"

    lines = [
        "| Method | Reviewed | Hits | Misses | Recall | Precision | First 90% | Goal |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for method, rows in reports.items():
        for row in rows:
            status = "met" if row.passed else "missed"
            if row.feasible is None:
                status = "unmeasured"
            elif not row.feasible:
                status = "infeasible"
            elif row.reviewed > row.budget:
                status = "over budget"
            lines.append(
                f"| {method} | {row.reviewed}/{row.total_input} ({row.review_fraction:.1%})"
                f" | {row.hits}/{row.keeper_count} | {row.misses} | {percent(row.recall)}"
                f" | {percent(row.precision)} | {row.min_review_for_90 or '—'} | {status} |"
            )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, default="holdout")
    parser.add_argument("--criteria", choices=CRITERIA, default="portfolio")
    parser.add_argument("--keepers", type=int, default=20, help="Top reference percent")
    parser.add_argument(
        "--review", type=int, nargs="+", default=BUDGETS, help="Review percentages"
    )
    parser.add_argument("--results", type=Path, default=HERE / "results")
    parser.add_argument("--json", action="store_true", help="Include missed IDs")
    args = parser.parse_args()
    try:
        reports = saved_reports(
            args.results,
            split=args.split,
            criteria=args.criteria,
            keepers=args.keepers,
            review=args.review,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(
            json.dumps(
                {
                    method: [r.model_dump() for r in rows]
                    for method, rows in reports.items()
                },
                indent=2,
            )
        )
    else:
        print(
            f"{args.split} · {args.criteria} · AI reference top {args.keepers}% · 90% recall within 30% review\n"
        )
        print(table(reports))
