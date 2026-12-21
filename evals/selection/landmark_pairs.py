"""Replay the matching experiment on every previously graded pair."""

import json
from pathlib import Path

from .repeat_pairs import evaluate, references

MEASURES = ("visual", "mutual", "aligned", "fraction", "cells", "spread")


def replay() -> dict:
    stored = json.loads(Path(__file__).with_name("landmark-pairs.json").read_text())
    output = {}
    for grade, near in [("repeat", False), ("near", True)]:
        refs = references(near=near)
        if stored.keys() != refs.keys():
            raise ValueError("Expected separate training and development records.")
        output[grade] = {
            name: evaluate(stored[name], labels, MEASURES)
            for name, labels in refs.items()
        }
    return output


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
