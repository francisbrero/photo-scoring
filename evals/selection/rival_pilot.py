"""Replay the two ten-photo choices and the training pilot in RIVALS.md."""

import json
from collections import Counter
from pathlib import Path

from .highlight_model import compare_orders, pilot

LETTERS = "ABCDEFGHIJ"
METHODS = (
    "app",
    "raw-keep",
    "raw-cut",
    "raw-both",
    "adj-keep",
    "adj-cut",
    "adj-both",
    "question-attention",
    "question-value",
    "last-attention",
    "last-value",
    "all",
    "control",
)


def qualifies(hits: int, gain: int) -> bool:
    """Fixed thresholds for the 640 choices and 98 misses of this pilot."""
    return hits >= 352 or (hits >= 288 and gain >= 40)


def answers(ballots: dict) -> dict:
    """Each answer string lists ten groups per direction, forward then reverse, twice."""
    questions = ("keep", "cut")
    if not ballots:
        raise ValueError("Expected some answers.")
    for row in ballots.values():
        if set(row) != set(questions) or any(
            not isinstance(s, str) or len(s) != 40 or set(s) - set(LETTERS)
            for s in row.values()
        ):
            raise ValueError("Expected 40 letters from A to J for both questions.")

    result = {}
    for q in questions:
        counts = Counter()
        photo = letter = 0
        for row in ballots.values():
            choices = row[q]
            counts.update(choices)
            for start in (0, 20):
                for i in range(start, start + 10):
                    a, b = choices[i], choices[i + 10]
                    photo += LETTERS.index(a) + LETTERS.index(b) == 9
                    letter += a == b
        result[q] = {
            "count": [counts[c] for c in LETTERS],
            "photo": photo,
            "letter": letter,
        }
    result["opposites"] = sum(
        a == b
        for row in ballots.values()
        for a, b in zip(row["keep"], row["cut"], strict=True)
    )
    return result


def replay() -> dict:
    def read(name: str) -> dict:
        return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))

    rankings = read("rival-orders.json")
    responses = read("rival-answers.json")
    control = read("highlight-pilot.json")
    reference = pilot()
    if reference.keys() != responses.keys() or reference.keys() != control.keys():
        raise ValueError("The answers and previous pilot must cover the same albums.")
    results = compare_orders(rankings, reference, METHODS)
    if any(rankings[k]["app"] != control[k]["app"] for k in reference):
        raise ValueError("The two pilots must use the same app rankings.")
    for name, row in results["30"].items():
        if row["denom"] != 640 or row["missed"] != 98:
            raise ValueError("The pilot uses 640 choices with 98 misses by the app.")
        if name not in ("app", "control"):
            row["qualifies"] = qualifies(row["hits"], row["gain"])
    return {"answers": answers(responses), "results": results}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
