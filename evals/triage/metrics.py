"""Ranking and rating metrics for an independently reviewed collection."""

import csv
from collections.abc import Mapping
from itertools import combinations, groupby
from pathlib import Path
from statistics import correlation, mean

from photo_score.triage.local import CRITERIA

from .dataset import CONDITIONS, references, split_for, variant

Scores = dict[str, dict[str, float]]


def ranks(values: list[float]) -> list[float]:
    """Average ranks for tied scores, in the original order."""
    result = [0.0] * len(values)
    rank = 1
    for _, indices in groupby(
        sorted(range(len(values)), key=values.__getitem__), values.__getitem__
    ):
        group = list(indices)
        for i in group:
            result[i] = rank + (len(group) - 1) / 2
        rank += len(group)
    return result


def compare(
    reference: Mapping[str, float], scores: Mapping[str, float], picks: list[str]
) -> dict:
    if set(reference) != set(scores) or len(reference) < 2:
        raise ValueError("Both rankings must contain the same photos.")
    if not picks or len(picks) != len(set(picks)) or not set(picks) <= set(scores):
        raise ValueError("The selection must contain distinct scored photos.")
    k = len(picks)
    ideal = sorted(reference, key=lambda n: (-reference[n], n))[:k]
    if len(set(reference.values())) < 2:
        raise ValueError("The reference must contain distinct ratings.")
    x = ranks(list(reference.values()))
    y = ranks([scores[n] for n in reference])
    rho = correlation(x, y) if len(set(y)) > 1 else None
    pairs = [
        (reference[i] - reference[j]) * (scores[i] - scores[j])
        for i, j in combinations(reference, 2)
        if reference[i] != reference[j]
    ]
    return {
        "spearman": None if rho is None else round(rho, 4),
        "pairs_pct": round(
            100 * mean(0.5 if p == 0 else float(p > 0) for p in pairs), 2
        ),
        "mae": round(mean(abs(scores[n] - reference[n]) for n in reference), 2),
        "unique_scores": len(set(scores.values())),
        "overlap": len(set(picks) & set(ideal)),
        "reference_mean": round(mean(reference.values()), 2),
        "ideal_mean": round(mean(reference[n] for n in ideal), 2),
        "selected_mean": round(mean(reference[n] for n in picks), 2),
        "ideal": ideal,
        "picks": picks,
    }


def write_scores(path: Path, data: Scores) -> None:
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file, ["file", *CRITERIA], delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        for name, row in data.items():
            writer.writerow({"file": name, **row})


def read_scores(path: Path) -> Scores:
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    data = {r["file"]: {key: float(r[key]) for key in CRITERIA} for r in rows}
    if len(data) != len(rows) or any(
        not 0 <= v <= 100 for row in data.values() for v in row.values()
    ):
        raise ValueError("Invalid or duplicate ratings.")
    return data


def summarize(
    data: Scores, split: str, top: int, selections: dict[str, list[str]] | None = None
) -> dict:
    labels = {n: row for n, row in references().items() if split_for(n) == split}
    names = sorted(labels)
    variants = {variant(n) for n in names} if split == "stress" else set()
    if set(data) != set(names) | variants:
        raise ValueError(
            f"Expected all {len(names) + len(variants)} {split} photos exactly once."
        )
    if not 0 < top <= 100:
        raise ValueError("Top percentage must be in (0, 100].")
    k = max(1, len(names) * top // 100)
    output = {"split": split, "count": len(names), "k": k}
    for key in CRITERIA:
        reference = {name: float(labels[name][key]) for name in names}
        scores = {name: data[name][key] for name in names}
        order = sorted(names, key=scores.get, reverse=True)[:k]
        if selections is not None and selections[key] != order:
            raise ValueError(
                f"Recorded scores cannot reproduce the actual {key} shortlist."
            )
        stats = compare(reference, scores, order)
        if variants:
            stats["original_wins"] = {
                condition: sum(
                    scores[n] > data[variant(n)][key]
                    for n in names
                    if variant(n).startswith(condition + "-")
                )
                for condition in CONDITIONS
            }
        output[key] = stats
    return output
