"""Audit forecasts of exact matches against the two original edits of each trip."""

import json
from pathlib import Path
from statistics import correlation, mean

from . import repeatability, support, votes

METHODS = ("training_average", "network", "calibrated", "standardized", "context")


def evaluate(forecasts: dict[str, float], hits: dict[str, tuple[int, int]]) -> dict:
    """Group by forecast before counting successes. Keep paired edits together."""
    if forecasts.keys() != hits.keys() or len(hits) < 3:
        raise ValueError("Expected paired edits for the same three or more trips.")
    if any(type(x) not in (int, float) or not 0 <= x <= 10 for x in forecasts.values()):
        raise ValueError("Forecasts must be between zero and ten.")
    if any(
        len(pair) != 2 or any(type(v) is not int or not 0 <= v <= 10 for v in pair)
        for pair in hits.values()
    ):
        raise ValueError("Expected two integer hit counts from zero through ten.")
    ordered = sorted(forecasts, key=lambda k: (forecasts[k], k))
    predicted = [forecasts[k] for k in ordered]
    observed = [mean(hits[k]) for k in ordered]
    absolute_error = mean(abs(forecasts[k] - v) for k in ordered for v in hits[k])
    groups = []
    step, extra = divmod(len(ordered), 3)
    start = 0
    for i in range(3):
        stop = start + step + int(i < extra)
        keys = ordered[start:stop]
        groups.append(
            {
                "trips": len(keys),
                "mean": mean(predicted[start:stop]),
                "actual": mean(observed[start:stop]),
                "passes": [sum(hits[k][j] >= 9 for k in keys) for j in (0, 1)],
            }
        )
        start = stop
    varies = len(set(predicted)) > 1 and len(set(observed)) > 1
    return {
        "predicted": mean(predicted),
        "observed": mean(observed),
        "absolute_error": absolute_error,
        "correlation": correlation(predicted, observed) if varies else None,
        "groups": groups,
    }


def replay() -> dict:
    """Read only anonymous estimates, shortlists and individual selections."""
    fixture = Path(__file__).with_name("calibration-forecasts.json")
    data = json.loads(fixture.read_text(encoding="utf-8"))
    dev = repeatability.development_edits()
    other = votes.training()
    orders = support.ranked_shortlists()
    if data.keys() != dev.keys() | other.keys() or orders.keys() != dev.keys():
        raise ValueError("Trip lists disagree.")
    results = {}
    for part, panel, names in [
        ("dev", dev, ("primary", "repeat")),
        ("other", other, ("first", "second")),
    ]:
        hits = {}
        for k, row in panel.items():
            entry = data[k]
            if len(entry["estimates"]) != len(METHODS):
                raise ValueError(f"Incorrect forecast count on {k}.")
            order = orders[k] if part == "dev" else entry["shortlist"]
            repeatability._check(order, 30)
            a, b = [len(set(order).intersection(row[name][:10])) for name in names]
            hits[k] = (a, b)
        results[part] = {
            method: evaluate({k: data[k]["estimates"][i] for k in panel}, hits)
            for i, method in enumerate(METHODS)
        }
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
