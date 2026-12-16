"""Summarize saved rankings and measure sensitivity to the choice of photos."""

import argparse
from pathlib import Path
from random import Random
from statistics import correlation, quantiles

from photo_score.triage.local import CRITERIA

from .dataset import HERE, SPLITS, references, split_for
from .metrics import ranks, read_scores, summarize


def paired_interval(
    reference: list[float], quick: list[float], local: list[float], repeats: int = 2000
) -> tuple[float, float]:
    """Bootstrap the difference in Spearman correlation, resampling whole photos."""
    if len(reference) != len(quick) or len(local) != len(quick):
        raise ValueError("Both methods must rate the same photos.")
    rng = Random(42)
    differences = []
    for _ in range(repeats):
        sample = rng.choices(range(len(reference)), k=len(reference))
        ref, a, b = [
            ranks([values[i] for i in sample]) for values in (reference, quick, local)
        ]
        if any(len(set(v)) < 2 for v in (ref, a, b)):
            continue
        differences.append(correlation(ref, b) - correlation(ref, a))
    if len(differences) < 2:
        raise ValueError("Too few distinct rankings to estimate a difference.")
    limits = quantiles(differences, n=40, method="inclusive")
    return round(limits[0], 3), round(limits[-1], 3)


def table(folder: Path, split: str, top: int) -> str:
    labels = references()
    names = sorted(n for n in labels if split_for(n) == split)
    methods = {
        label: read_scores(folder / f"{version}-{split}.tsv")
        for label, version in (
            ("Estimates", "quick-v3"),
            ("Qwen aesthetics", "unblended-v5"),
            ("Local AI", "qwen-v5"),
        )
    }
    stats = {name: summarize(scores, split, top) for name, scores in methods.items()}
    lines = [
        "| Criterion | Method | Rank ρ | Pairs | MAE | Matches | Mean of picks |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    intervals = []
    for key in CRITERIA:
        for label, summary in stats.items():
            row = summary[key]
            lines.append(
                f"| {key.title()} | {label} | {row['spearman']} | {row['pairs_pct']}% |"
                f" {row['mae']} | {row['overlap']}/{summary['k']} | {row['selected_mean']} |"
            )
        low, high = paired_interval(
            [float(labels[n][key]) for n in names],
            [methods["Estimates"][n][key] for n in names],
            [methods["Local AI"][n][key] for n in names],
        )
        intervals.append(f"{key.title()} [{low:+.3f}, {high:+.3f}]")
    return "\n".join(
        [
            *lines,
            "",
            "Local AI minus estimates, 95% paired bootstrap intervals for Δρ",
            *intervals,
        ]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, default="holdout")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--results", type=Path, default=HERE / "results")
    args = parser.parse_args()
    print(table(args.results, args.split, args.top))
