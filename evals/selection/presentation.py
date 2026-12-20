"""Audit the presentation of independently edited development sheets."""

import hashlib
import json
from pathlib import Path

import numpy as np

from . import editor, expansion, supplement
from .repeatability import _check


def positions(salt: str) -> np.ndarray:
    """Return original and shuffled display positions for each underlying photo."""
    order = sorted(
        range(100),
        key=lambda j: hashlib.sha256(f"repeat-1/{salt}/{j}".encode()).digest(),
    )
    return np.stack((np.arange(100), np.argsort(order)))


def ballots(*, extra_training: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Pair two original ten-choice edits. Amsterdam used a different layout."""
    if extra_training:
        rows = supplement.choices()
        salts = list(rows)
    else:
        repeats = json.loads(Path(__file__).with_name("editor-repeat.json").read_text())
        primary = editor.choices()
        rows = {
            k: {"primary": primary[k], "repeat": repeats[k]}
            for k in primary
            if k != "ams"
        } | expansion.choices()
        salts = [
            f"{i:02}" if name in primary else name
            for i, name in enumerate(rows, start=2)
        ]
    display = np.stack([positions(salt) for salt in salts])
    picks = np.zeros_like(display)
    for votes, edits in zip(picks, rows.values(), strict=True):
        for row, name in zip(votes, ("primary", "repeat"), strict=True):
            cells = edits[name][:10]
            _check(cells, 10)
            row[np.array(cells) - 1] = [2] * 5 + [1] * 5
    return display, picks


def compare(
    picks: np.ndarray, condition: np.ndarray, *, eligible: np.ndarray | None = None
) -> dict:
    """Condition on a disagreement about one frame. Resample entire albums."""
    if picks.shape != condition.shape or picks.shape[1:] != (2, 100):
        raise ValueError("Compare two displays of each 100-photo trip.")
    other = picks[:, ::-1]
    included = picks & ~other & (condition != condition[:, ::-1])
    if eligible is not None:
        included &= eligible
    wins = (included & condition).sum(axis=(1, 2))
    trials = included.sum(axis=(1, 2))
    if not trials.sum():
        raise ValueError("No matching disagreements.")
    draws = np.random.default_rng(42).integers(
        len(picks), size=(20_000, len(picks)), dtype=np.int16
    )
    n = trials[draws].sum(axis=1)
    rates = wins[draws].sum(axis=1)[n > 0] / n[n > 0]
    return {
        "selected": int(wins.sum()),
        "disagreements": int(trials.sum()),
        "share": round(float(wins.sum() / trials.sum()), 4),
        "interval": np.round(np.quantile(rates, [0.025, 0.975]), 4).tolist(),
    }


def audit(*, extra_training: bool = False) -> dict:
    display, votes = ballots(extra_training=extra_training)
    page = display >= 50
    same_page = page == page[:, ::-1]
    last = display % 10 == 9
    row = display // 10
    return {
        "trips": len(votes),
        "second_page": compare(votes > 0, page),
        "second_page_strongest": compare(votes == 2, page),
        "later_row_same_page": compare(
            votes > 0, row > row[:, ::-1], eligible=same_page
        ),
        "rightmost_column_same_page": compare(votes > 0, last, eligible=same_page),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {"development": audit(), "extra": audit(extra_training=True)}, indent=2
        )
    )
