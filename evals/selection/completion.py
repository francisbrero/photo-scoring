"""Measure how much changing only the last fifteen app suggestions can recover."""

import hashlib
import json
from pathlib import Path
from typing import NamedTuple

from . import gaps, supplement
from .repeatability import _check

BALLOTS = Path(__file__).with_name("completion-edits.json")


class Page(NamedTuple):
    key: str
    repeat: int
    locked: list[int]
    candidates: list[int]


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"complete-edit-v1/{text}".encode("ascii")).digest()


def orders() -> dict[str, list[int]]:
    rows = json.loads(gaps.ORDERS.read_text(encoding="utf-8"))
    if rows.keys() != supplement.VALIDATION_FOLDS.keys():
        raise ValueError("Expected the original development trips only.")
    del rows["ams"]
    for row in rows.values():
        _check(row, 100)
    return rows


def assignments() -> list[list[Page]]:
    """Shuffle the two parts of each sheet independently in each review."""
    rows = orders()
    groups = [[], [], []]
    for i, key in enumerate(sorted(rows, key=lambda k: _digest(f"trip/{k}"))):
        for repeat in range(2 if i < 9 else 1):
            n = (i + repeat) % 3
            locked = sorted(
                rows[key][:15], key=lambda j: _digest(f"locked/{n}/{key}/{j}")
            )
            candidates = sorted(
                rows[key][15:], key=lambda j: _digest(f"candidate/{n}/{key}/{j}")
            )
            groups[n].append(Page(key, repeat, locked, candidates))
    for n, group in enumerate(groups):
        group.sort(key=lambda page: _digest(f"show/{n}/{page.key}"))
    return groups


def decode(data: list) -> tuple[dict[str, list[int]], dict[str, list[int]]]:
    """Recover the added photographs in file digest order (one-based IDs)."""
    groups = assignments()
    if not isinstance(data, list) or len(data) != len(groups):
        raise ValueError("Expected three reviewers.")
    edits = ({}, {})
    for group, answers in zip(groups, data, strict=True):
        if not isinstance(answers, list) or len(answers) != len(group):
            raise ValueError("Expected exactly 50 answers from each reviewer.")
        for page, votes in zip(group, answers, strict=True):
            if (
                not isinstance(votes, list)
                or len(votes) != 15
                or any(
                    type(i) is not int or not 1 <= i <= len(page.candidates)
                    for i in votes
                )
                or len(set(votes)) != 15
            ):
                raise ValueError("Expected fifteen distinct candidate numbers in 1–85.")
            edits[page.repeat][page.key] = [page.candidates[i - 1] for i in votes]
    return edits


def compare(rows: dict, targets: dict, additions: dict) -> dict:
    """Compare two lists with the same first fifteen on the same pair of edits."""
    import numpy as np

    if rows.keys() != additions.keys():
        raise ValueError("Expected one completion for every trip.")
    results = {}
    delta = []
    gained = lost = 0
    for key in sorted(rows):
        locked = set(rows[key][:15])
        app = set(rows[key][:30])
        _check(additions[key], 15)
        completed = locked.union(additions[key])
        if len(completed) != 30:
            raise ValueError("Added a frame already included.")
        edits = [set(targets[key][name]) for name in ("primary", "repeat")]
        for name, shortlist in (
            ("locked", locked),
            ("app", app),
            ("completed", completed),
        ):
            totals = results.setdefault(
                name, dict(primary=0, repeat=0, edits=0, both=0)
            )
            a, b = [len(shortlist & picks) for picks in edits]
            totals["primary"] += a
            totals["repeat"] += b
            totals["edits"] += (a >= 9) + (b >= 9)
            totals["both"] += min(a, b) >= 9
        plus = sum(len((completed - app) & picks) for picks in edits)
        minus = sum(len((app - completed) & picks) for picks in edits)
        gained += plus
        lost += minus
        delta.append(plus - minus)
    rng = np.random.default_rng(20261220)
    draws = rng.choice(delta, size=(20_000, len(delta)))
    return {
        "trips": len(delta),
        **results,
        "gained": gained,
        "lost": lost,
        "difference_pp": round(float(np.mean(delta) * 5), 2),
        "interval_pp": np.percentile(draws.mean(axis=1) * 5, [2.5, 97.5])
        .round(2)
        .tolist(),
    }


def audit(path: Path = BALLOTS) -> dict:
    from . import mosaic
    from .repeatability import development_edits, development_shortlists

    first, repeat = decode(json.loads(path.read_text(encoding="utf-8")))
    rows, targets = orders(), development_edits()
    result = compare(rows, targets, first)
    result["agreement"] = {
        "trips": len(repeat),
        "shared_additions": sum(len(set(first[k]) & set(v)) for k, v in repeat.items()),
        "change_in_hits": sum(
            len(set(v) & set(edit)) - len(set(first[k]) & set(edit))
            for k, v in repeat.items()
            for edit in targets[k].values()
        ),
    }
    for name, prior in (
        ("original", development_shortlists()),
        ("shuffled", development_shortlists(shuffled=True)),
        ("mosaic", {k: v["sheet"] for k, v in mosaic.choices().items()}),
    ):
        extra = {
            k: [j for j in prior[k] if j not in order[:15]][:15]
            for k, order in rows.items()
        }
        result[name] = compare(rows, targets, extra)["completed"]
    return result


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
