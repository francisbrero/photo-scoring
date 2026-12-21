"""Replay the caption transfer experiment without images, captions or checkpoints."""

import json
from pathlib import Path

from .repeat_pairs import evaluate, references


def replay() -> dict:
    stored = json.loads(Path(__file__).with_name("caption-pairs.json").read_text())
    refs = references()
    if stored.keys() != refs.keys():
        raise ValueError("Expected separate training and development records.")
    return {
        name: evaluate(
            stored[name], labels, ("visual", "caption", "content"), allow_subset=True
        )
        for name, labels in refs.items()
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
