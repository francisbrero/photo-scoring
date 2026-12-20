"""Audit the two anonymized five-photo edits for every development trip."""

import hashlib
import json
from pathlib import Path

from . import gaps, repetitions, supplement
from .repeatability import _check

ORDERS = Path(__file__).with_name("opening-orders.json")
JUDGMENTS = Path(__file__).with_name("opening-judgments.json")


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"five-pictures-v1/{text}".encode("ascii")).digest()


def orders(path: Path = ORDERS) -> dict[str, list[list[int]]]:
    pairs = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(pairs, dict) or set(pairs) != set(repetitions.trips()) | {"ams"}:
        raise ValueError("Expected the 430 permitted development and training trips.")
    baseline = json.loads(gaps.ORDERS.read_text(encoding="utf-8"))
    for key, pair in pairs.items():
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"Expected two orders on {key}.")
        original, candidate = pair
        _check(original, 15)
        _check(candidate, 15)
        if set(original) != set(candidate):
            raise ValueError(f"First fifteen changed on {key}.")
        if key in baseline and original != baseline[key][:15]:
            raise ValueError(f"Different starting order on {key}.")
    return pairs


def assignments(pairs: dict) -> list[list[tuple]]:
    """Construct independent orders for trips, methods and photos in each set."""
    groups = [[], [], []]
    for i, key in enumerate(sorted(pairs, key=lambda k: _digest(f"trip/{k}"))):
        for repeat in range(2 if i < 50 else 1):
            n = (i + repeat) % 3
            prefix = f"{n}/{key}/"
            methods = sorted(range(2), key=lambda m, p=prefix: _digest(f"pair/{p}{m}"))
            frames = [
                sorted(
                    pairs[key][m][:5],
                    key=lambda j, p=f"{prefix}{m}/": _digest(f"frame/{p}{j}"),
                )
                for m in methods
            ]
            groups[n].append((key, repeat, methods, frames))
    for n, group in enumerate(groups):
        group.sort(key=lambda t: _digest(f"show/{n}/{t[0]}"))
    return groups


def decode(token: str, methods: list[int]) -> tuple[int, int, int]:
    """Return preferred method (2 for tie) and repetition for original and candidate."""
    if (
        not isinstance(token, str)
        or len(token) != 3
        or token[0] not in "ABT"
        or set(token[1:]) - set("012")
    ):
        raise ValueError("Expected one choice and two repetition judgments.")
    choice = 2 if token[0] == "T" else methods["AB".index(token[0])]
    return choice, int(token[1 + methods.index(0)]), int(token[1 + methods.index(1)])


def judgments(pairs: dict, path: Path = JUDGMENTS) -> dict[str, list[tuple]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.keys() != pairs.keys():
        raise ValueError("One set of judgments is required per trip.")
    labels = {key: {} for key in pairs}
    for group in assignments(pairs):
        for key, repeat, methods, _ in group:
            row = raw[key]
            if not isinstance(row, list) or len(row) <= repeat:
                raise ValueError(f"Missing review on {key}.")
            labels[key][repeat] = decode(row[repeat], methods)
    if any(len(row) != len(labels[key]) for key, row in raw.items()):
        raise ValueError("Unexpected extra judgments.")
    return {k: [row[j] for j in range(len(row))] for k, row in labels.items()}


def report(pairs: dict, labels: dict) -> dict:
    same = {k for k, (a, b) in pairs.items() if set(a[:5]) == set(b[:5])}
    repeats = [v for v in labels.values() if len(v) == 2]

    def count(keys):
        rows = [labels[k][0] for k in keys]
        return {
            name: [sum(r[i] == j for r in rows) for j in range(3)]
            for i, name in enumerate(("preference", "original", "candidate"))
        }

    return {
        "all": count(pairs),
        "development": count(supplement.VALIDATION_FOLDS),
        "identical": count(same),
        "different": count(pairs.keys() - same),
        "repeat_trips": len(repeats),
        "same_preference": sum(a[0] == b[0] for a, b in repeats),
        "same_repetition": sum(a[i] == b[i] for a, b in repeats for i in (1, 2)),
    }


if __name__ == "__main__":
    pairs = orders()
    print(json.dumps(report(pairs, judgments(pairs)), indent=2))
