"""Audit one pooled display order and the exact first frame of each series."""

from dataclasses import dataclass

from photo_score.triage.keepers import evaluate_keepers


@dataclass(frozen=True)
class Series:
    name: str
    frames: list[str]
    choices: list[str]


def measure_series(series: list[Series], order: list[str], unscored: list[str]) -> dict:
    if not all(
        isinstance(values, list) and all(isinstance(v, str) for v in values)
        for values in (order, unscored)
    ):
        raise ValueError("Provide two lists of image IDs.")
    if len({s.name for s in series}) != len(series):
        raise ValueError("Series names must be distinct.")
    if any(not s.choices or not set(s.choices) <= set(s.frames) for s in series):
        raise ValueError("Choose at least one frame from each series.")
    ids = [frame for s in series for frame in s.frames]
    choices = [frame for s in series for frame in s.choices]
    supplied = order + unscored
    if len(set(supplied)) != len(supplied) or set(supplied) != set(ids):
        raise ValueError(
            "Supply each photo once, either ranked or explicitly unscored."
        )
    metrics = evaluate_keepers(ids, choices, order)
    position = {frame: n for n, frame in enumerate(order)}
    first = {}
    seen = set(order[: metrics.reviewed])
    for s in series:
        if len(s.choices) == 1:
            scored = (frame for frame in s.frames if frame in position)
            winner = min(scored, key=position.get, default=None)
            first[s.name] = winner == s.choices[0]
    return {
        "total": metrics.total_input,
        "budget": metrics.budget,
        "reviewed": metrics.reviewed,
        "unscored": metrics.unscored,
        "hits": metrics.hits,
        "marked": metrics.keeper_count,
        "recall": metrics.recall,
        "to_90": metrics.min_review_for_90,
        "scenes_reviewed": sum(not seen.isdisjoint(s.frames) for s in series),
        "single_choice_hits": sum(first.values()),
        "single_choice_scenes": len(first),
        "single_choice_by_scene": first,
    }
