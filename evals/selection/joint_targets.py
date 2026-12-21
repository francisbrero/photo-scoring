"""Rebuild the joint opening training labels from the published editor records."""

import json
from pathlib import Path

import numpy as np

from photo_score.triage import opening_ensemble

from . import mosaic, reasons, repetitions, stories, supplement, support, votes

_NAMES = (
    "release",
    "votes",
    "support",
    "budget",
    "preference",
    "reason",
    "represent",
    "context",
    "contrast",
)
FAMILIES = dict(zip(_NAMES, opening_ensemble.FAMILIES, strict=True))
_DEVELOPMENT = len(supplement.VALIDATION_FOLDS)
_BUDGETS = (5, 10, 30)


def _votes(variant: str, keys: list[str], original: np.ndarray) -> np.ndarray:
    """Replace only the 288 training-only rows, keeping the development votes."""
    panels = votes.training()
    sheets = mosaic.choices() if variant == "sheet" else {}
    result = original.copy()
    for i, key in enumerate(keys[_DEVELOPMENT:], _DEVELOPMENT):
        panel = panels[key]
        edits = [panel["first"], panel["second"]]
        if variant != "both":
            edits.extend([panel["third"], panel["fourth"]])
        if key in sheets:
            edits.append(sheets[key]["sheet"])
        indices = np.array(edits) - 1
        for j, size in enumerate(_BUDGETS):
            counts = np.bincount(indices[:, :size].ravel(), minlength=100)
            result[i, :, j] = counts / len(edits)
    return result


def _read(name: str) -> dict:
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


def _preferences(variant: str, keys: list[str], original: np.ndarray) -> np.ndarray:
    """Store zero-based left and right IDs followed by right and left counts."""
    rows = _read("story-votes.json")
    stories.summarize(rows)
    result = np.zeros((len(keys), 20, 4), np.float32)
    for i, key in enumerate(keys[_DEVELOPMENT:], _DEVELOPMENT):
        left, right, _, first, second = rows[key]
        for j, (a, b) in enumerate(zip(left, right, strict=True)):
            a, b = a - 1, b - 1
            result[i, j, :2] = a, b
            if variant == "equal" and original[i, a, 1] != original[i, b, 1]:
                continue
            # The second reviewer saw the same pair with the sides exchanged.
            for answers, left_choice in ((first, "L"), (second, "R")):
                grade, choice = answers[2 * j : 2 * j + 2]
                if choice == "T" or (variant == "similar" and grade == "0"):
                    continue
                result[i, j, 3 if choice == left_choice else 2] += 1
    return result


def _reasons(keys: list[str]) -> np.ndarray:
    """Average two judgments separately for five reasons and three impact grades."""
    rows = _read("reason-reviews.json")
    reasons.compare(votes.training(), rows)
    result = np.zeros((len(keys), 100, 8), np.float32)
    for i, key in enumerate(keys[_DEVELOPMENT:], _DEVELOPMENT):
        for index, first, second in rows[key]:
            for category, grade in (first, second):
                result[i, index - 1, reasons.CATEGORIES.index(category)] += 0.5
                result[i, index - 1, 5 + int(grade)] += 0.5
    return result


def targets(
    family: str, variant: str, keys: list[str], original: np.ndarray
) -> tuple[np.ndarray, np.ndarray | None]:
    """Supply votes and optional auxiliary labels in the original 430-trip order.

    Start with Scene coverage ballots in file digest order. Keep the empty
    Amsterdam row so the caller can apply the same training mask to all inputs.
    """
    if variant not in FAMILIES.get(family, ()):
        raise ValueError(f"Unknown joint opening fit {family!r}, {variant!r}.")
    if keys != ["ams", *repetitions.trips()]:
        raise ValueError("Expected the pilot and training trips in the original order.")
    if (
        original.shape != (len(keys), 100, 3)
        or original.dtype != np.float32
        or original[0].any()
        or not np.all((0 <= original) & (original <= 1))
        or not np.allclose(original[1:].sum(axis=1), _BUDGETS, rtol=0, atol=2e-5)
    ):
        raise ValueError(
            "Expected an empty pilot and valid five, ten and thirty votes."
        )

    if family == "votes":
        return _votes(variant, keys, original), None
    if family == "support":
        development, extra = support.panels()
        panels = development | extra
        result = np.zeros_like(original)
        for i, key in enumerate(keys[1:], 1):
            result[i] = support.targets(panels[key])
        return result, None
    if family == "preference":
        return original, _preferences(variant, keys, original)
    if family == "reason":
        return original, _reasons(keys)
    return original, None
