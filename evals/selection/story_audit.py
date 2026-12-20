"""Replay the blind check of repeating a story within five slots."""

import itertools
import json
from pathlib import Path

import numpy as np

from . import stories, validation_screen


def _load(file: str) -> dict:
    return json.loads(Path(__file__).with_name(file).read_text())


def methods() -> dict[str, dict[str, list[int]]]:
    study = _load("story-orders.json")["repetition-0.25"]
    return {
        "released": validation_screen.reference_order(),
        "alternative": _load("alternatives-orders.json"),
        "penalty": {k: x[0] for k, x in study.items()},
    }


def compare(answers: dict) -> dict:
    """Each unique pair of pictures within a trip gets just two grades."""
    variants = methods()
    keys = sorted(variants["released"])
    if sorted(answers) != keys or any(sorted(v) != keys for v in variants.values()):
        raise ValueError(
            "Expected the same trips in all three rankings and both reviews."
        )
    result = {}
    lookup = {}
    for key in keys:
        for i, j, first, second in answers[key]:
            if (
                type(i) is not int
                or type(j) is not int
                or not 1 <= i < j <= 100
                or (key, i, j) in lookup
            ):
                raise ValueError(f"Invalid or duplicate pair on {key}.")
            lookup[key, i, j] = (first, second)
    result["agreement"] = stories.agreement(*zip(*lookup.values(), strict=True))
    used = set()
    counts = {}
    for name, ranking in variants.items():
        grades = []
        for key in keys:
            pairs = [
                (key, i, j)
                for i, j in itertools.combinations(sorted(ranking[key][:5]), 2)
            ]
            if len(set(pairs)) != 10 or not set(pairs).issubset(lookup):
                raise ValueError(f"Incomplete pair judgments on {key}.")
            used.update(pairs)
            grades.append([[int(code[0]) for code in lookup[p]] for p in pairs])
        scores = np.array(grades)
        strongest = scores.max(axis=1)
        repeated = strongest >= 1
        counts[name] = repeated.mean(axis=1)
        result[name] = {
            "pairs": (scores >= 1).sum(axis=(0, 1)).tolist(),
            "trips": repeated.sum(axis=0).tolist(),
            "mean": float(counts[name].sum()),
            "substitutes": (strongest == 2).sum(axis=0).tolist(),
            "shared": int(((scores >= 1).all(axis=2)).any(axis=1).sum()),
        }
    if used != lookup.keys():
        raise ValueError("Unexpected pair outside the three sets.")
    rng = np.random.default_rng(20261221)
    samples = rng.integers(len(keys), size=(20_000, len(keys)))
    for base, new in itertools.combinations(counts, 2):
        change = counts[new] - counts[base]
        result[f"{new} vs {base}"] = {
            "change": float(change.sum()),
            "interval": np.quantile(
                change[samples].sum(axis=1), [0.025, 0.975]
            ).tolist(),
        }
    return result


if __name__ == "__main__":
    print(json.dumps(compare(_load("story-check.json")), indent=2))
