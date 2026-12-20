"""Replay all six comparisons between four blind edits on the same training photos."""

import hashlib
import json
from itertools import combinations
from pathlib import Path

from . import scale, supplement


def display_order(key: str) -> list[int]:
    """One-based digest positions in the order shown to the new shuffled editor."""

    def priority(j: int) -> bytes:
        return hashlib.sha256(f"more-edits-v1/{key}/{j}".encode()).digest()

    return [j + 1 for j in sorted(range(100), key=priority)]


def training() -> dict:
    file = Path(__file__).with_name("more-edits.json")
    added = json.loads(file.read_text(encoding="utf-8"))
    albums, older = scale.training()
    trips = supplement.manifest() | albums
    old = supplement.choices() | older
    supplement.validate_edits(trips, added)
    return {
        k: {
            "first": old[k]["primary"],
            "second": old[k]["repeat"],
            "third": added[k]["primary"],
            "fourth": added[k]["repeat"],
        }
        for k in sorted(trips)
    }


def comparisons() -> dict:
    rows = training()
    names = list(next(iter(rows.values())))
    return {
        f"{a} vs {b}": scale.agreement(
            {key: {"primary": row[a], "repeat": row[b]} for key, row in rows.items()}
        )
        for a, b in combinations(names, 2)
    }


if __name__ == "__main__":
    print(json.dumps(comparisons(), indent=2))
