"""Sample and compare blind photographic pairs. See STORIES.md."""

from __future__ import annotations

import hashlib
from typing import NamedTuple


class Pair(NamedTuple):
    """Frame numbers start at one, in digest order."""

    left: int
    right: int
    stratum: str


def _ranks(values):
    """Midranks, with ties sharing the mean of their one-based ranks."""
    import numpy as np

    _, indices, counts = np.unique(values, return_inverse=True, return_counts=True)
    return (counts.cumsum() - (counts - 1) / 2)[indices]


def sample(trip: str, similarities) -> list[Pair]:
    """Draw 20 pairs without using any grades, model rankings or edits."""
    import numpy as np

    views = np.asarray(similarities, dtype=np.float16)
    if views.shape != (10, 100, 100) or not np.isfinite(views).all():
        raise ValueError("Expected ten complete similarity matrices.")
    if not np.array_equal(views, views.transpose(0, 2, 1)):
        raise ValueError("Expected symmetric similarities.")
    i, j = np.triu_indices(100, 1)
    scores = views[:, i, j].astype(np.float64)
    ranks = np.array([_ranks(row) for row in scores[:6]])
    # All rows have the same size, so the percentile divisor cancels.
    strata = [
        ("visual", 8, scores[:6].mean(0)),
        ("subject", 6, scores[[6, 7, 9]].mean(0)),
        ("disagreement", 3, np.ptp(ranks, axis=0)),
        ("random", 3, np.zeros(len(i))),
    ]
    names = [f"stories-v1/{trip}/{a + 1}/{b + 1}/" for a, b in zip(i, j, strict=True)]

    def digest(p: int, role: str) -> bytes:
        return hashlib.sha256((names[p] + role).encode()).digest()

    order = sorted(range(len(i)), key=lambda p: digest(p, "draw"))
    uses = [0] * 101
    drawn = {}
    for label, amount, metric in strata:
        for p in sorted(order, key=lambda p: -metric[p]):
            a, b = int(i[p]) + 1, int(j[p]) + 1
            if p in drawn or uses[a] >= 2 or uses[b] >= 2:
                continue
            if digest(p, "side")[0] < 128:
                a, b = b, a
            drawn[p] = Pair(a, b, label)
            uses[a] += 1
            uses[b] += 1
            amount -= 1
            if amount == 0:
                break
    return [drawn[p] for p in sorted(drawn, key=lambda p: digest(p, "order"))]


def agreement(first: list[str], reversed_second: list[str]) -> dict[str, int]:
    """Compare visible answers for pairs displayed with exchanged sides."""
    if not first or len(first) != len(reversed_second):
        raise ValueError("Both reviewers must answer all the pairs.")
    result = dict(
        pairs=len(first),
        first_flags=0,
        second_flags=0,
        shared_flags=0,
        same_repetition=0,
        same_grade=0,
        same_choice=0,
        two_decisions=0,
        same_decision=0,
    )
    flip = str.maketrans("LR", "RL")
    for a, b in zip(first, reversed_second, strict=True):
        if any(len(s) != 2 or s[0] not in "012" or s[1] not in "LRT" for s in (a, b)):
            raise ValueError("Expected grade 0, 1 or 2 and a choice of L, R or T.")
        x, y = a[0] != "0", b[0] != "0"
        result["first_flags"] += x
        result["second_flags"] += y
        result["shared_flags"] += x and y
        result["same_repetition"] += x == y
        result["same_grade"] += a[0] == b[0]
        same = a[1] == b[1].translate(flip)
        result["same_choice"] += same
        if a[1] != "T" and b[1] != "T":
            result["two_decisions"] += 1
            result["same_decision"] += same
    return result


def summarize(rows: dict[str, list]) -> dict[str, dict[str, int]]:
    """Audit the training sample and count votes without any photos or models."""
    from collections import Counter

    keys = [
        f"{label}{i + 1:03}" for label, n in (("u", 96), ("v", 192)) for i in range(n)
    ]
    if not isinstance(rows, dict) or set(rows) != set(keys):
        raise ValueError("Expected the 288 training trips.")
    groups = {
        "pilot": [],
        "additional": [],
        "all": [],
        "visual": [],
        "subject": [],
        "disagreement": [],
        "random": [],
    }
    rules = {"v": "visual", "s": "subject", "d": "disagreement", "r": "random"}
    for index, key in enumerate(keys):
        left, right, labels, a, b = rows[key]
        if (
            len(left) != 20
            or len(right) != 20
            or len(a) != 40
            or len(b) != 40
            or Counter(labels) != Counter(v=8, s=6, d=3, r=3)
        ):
            raise ValueError(f"Incomplete pair votes on {key}.")
        if (
            any(type(i) is not int or not 1 <= i <= 100 for i in left + right)
            or max(Counter(left + right).values()) > 2
        ):
            raise ValueError(f"Invalid frame numbers on {key}.")
        seen = set()
        for i, (one, two, rule) in enumerate(zip(left, right, labels, strict=True)):
            pair = tuple(sorted((one, two)))
            if one == two or pair in seen:
                raise ValueError(f"Duplicated pair or frame on {key}.")
            seen.add(pair)
            for name in ("pilot" if index < 24 else "additional", "all", rules[rule]):
                groups[name].append((a[2 * i : 2 * i + 2], b[2 * i : 2 * i + 2]))
    return {
        name: agreement(*zip(*votes, strict=True)) for name, votes in groups.items()
    }


if __name__ == "__main__":
    import json
    from pathlib import Path

    source = Path(__file__).with_name("story-votes.json")
    print(json.dumps(summarize(json.loads(source.read_text())), indent=2))
