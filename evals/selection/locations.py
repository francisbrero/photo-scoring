"""Audit independent editor points on the training sample in LOCATIONS.md."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Iterable

from . import reasons, votes


CELLS = tuple(f"{column}{row}" for row in "1234" for column in "ABCD")
GLOBAL = "XX"
CENTER = {"B2", "C2", "B3", "C3"}


def layout(group: int, reviewer: int) -> list[list[tuple[str, int]]]:
    """The 24 training trips in the pilot precede the six groups of 44."""
    if type(group) is not int or group not in range(7) or reviewer not in (0, 1):
        raise ValueError("Unknown group or editor.")
    training = votes.training()
    keys = sorted(training)
    if len(keys) != 288 or keys[:24] != [f"u{i:03}" for i in range(1, 25)]:
        raise ValueError("The training sample has changed.")
    sample = keys[:24] if not group else keys[24 + (group - 1) * 44 : 24 + group * 44]

    def order(row: tuple[str, int]) -> bytes:
        k, i = row
        return hashlib.sha256(f"anchor-v1/{reviewer}/{k}/{i}".encode("ascii")).digest()

    items = sorted(
        ((k, i) for k in sample for i in reasons.sample(k, training[k])), key=order
    )
    return [items[j : j + 16] for j in range(0, len(items), 16)]


def _chance(rows: list[tuple[str, str]]) -> int:
    # Number of matches in the Cartesian product of the two marginal samples.
    a = Counter(x for x, _ in rows)
    b = Counter(x for _, x in rows)
    return sum(a[k] * b[k] for k in a)


def agreement(rows: Iterable[tuple[str, str]]) -> dict:
    """Compare exact agreement, including global votes, and jointly local pairs."""
    pairs = list(rows)
    n = len(pairs)
    if not n or any(
        not isinstance(v, str) or v not in (*CELLS, GLOBAL)
        for a, b in pairs
        for v in (a, b)
    ):
        raise ValueError("Expected pairs of A1 through D4 or XX.")
    exact = sum(a == b for a, b in pairs)
    marginal = _chance(pairs)
    denom = n * n - marginal
    kappa = (exact * n - marginal) / denom if denom else None
    local = [(a, b) for a, b in pairs if GLOBAL not in (a, b)]
    m = len(local)
    same = sum(a == b for a, b in local)
    nearby = sum(
        abs(ord(a[0]) - ord(b[0])) <= 1 and abs(int(a[1]) - int(b[1])) <= 1
        for a, b in local
    )
    outside = sum(v not in CENTER for row in local for v in row)
    chance = _chance(local)
    # Check the criteria with integer comparisons, including the boundary.
    passed = (
        5 * m >= 3 * n
        and 20 * exact >= 7 * n
        and denom > 0
        and 4 * (n * exact - marginal) >= denom
        and 2 * outside >= m
        and 20 * (same * m - chance) >= 3 * m * m
    )
    return dict(
        photos=n,
        exact=exact,
        kappa=kappa,
        local=m,
        local_exact=same,
        local_expected=chance / (m * m) if m else None,
        adjacent=nearby,
        off_center=outside,
        global_pair=exact - same,
        eligible=passed,
    )


def compare(reviews: dict, reasons_by_trip: dict, keys: set[str]) -> dict:
    """The groups refer to the prior reason votes, independent of the locations."""
    if not keys or reviews.keys() != keys or not keys <= reasons_by_trip.keys():
        raise ValueError("Expected the complete set of training trips.")
    labels = (*reasons.CATEGORIES, "different")
    groups = {key: [] for key in labels}
    training = votes.training()
    if not keys <= training.keys():
        raise ValueError("A location came from outside training.")
    for key in sorted(keys):
        expected = list(reasons.sample(key, training[key]))
        for source in (reviews, reasons_by_trip):
            rows = source[key]
            if (
                not isinstance(rows, list)
                or any(
                    not isinstance(row, list)
                    or len(row) != 3
                    or type(row[0]) is not int
                    for row in rows
                )
                or [row[0] for row in rows] != expected
            ):
                raise ValueError(f"{key} does not match the fixed sample.")
        for (_, a, b), (_, u, v) in zip(
            reviews[key], reasons_by_trip[key], strict=True
        ):
            if any(
                not isinstance(t, str)
                or len(t) != 2
                or t[0] not in reasons.CATEGORIES
                or t[1] not in "012"
                for t in (u, v)
            ):
                raise ValueError("Invalid reason vote.")
            label = u[0] if u[0] == v[0] else "different"
            groups[label].append((a, b))
    return dict(
        total=agreement(pair for label in labels for pair in groups[label]),
        by_reason={label: agreement(group) for label, group in groups.items() if group},
    )


def measure(reviews: dict) -> dict:
    previous = json.loads(
        Path(__file__).with_name("reason-reviews.json").read_text(encoding="utf-8")
    )
    pilot = {f"u{i:03}" for i in range(1, 25)}
    if reviews.keys() not in (pilot, previous.keys()):
        raise ValueError("Expected all 24 pilot trips or all 288 training trips.")

    def section(keys: set[str]) -> dict:
        return compare({k: reviews[k] for k in keys}, previous, keys)

    result = {"pilot": section(pilot)}
    if reviews.keys() != pilot:
        if not result["pilot"]["total"]["eligible"]:
            raise ValueError("Location pilot did not qualify.")
        result.update(
            remaining=section(set(reviews) - pilot), all=section(set(reviews))
        )
    return result


PILOT_SHA256 = "3e9a0c9a7ff11da59dd67113d1c43a49ec9f65958ee372fd0476ffa710d9cd37"
REVIEWS_SHA256 = "7933c6c8b231b87426a63e33809dee6110361067b5d9e1b0ca81f75acded1e04"


def replay() -> dict:
    """Verify the pilot did not change when adding the other six groups."""
    path = Path(__file__).with_name("location-reviews.json")
    reviews = json.loads(path.read_text(encoding="utf-8"))
    pilot = {key: reviews.get(key) for key in (f"u{i:03}" for i in range(1, 25))}
    raw = json.dumps(pilot, sort_keys=True, allow_nan=False).encode("ascii")
    if hashlib.sha256(raw).hexdigest() != PILOT_SHA256:
        raise ValueError("The frozen location pilot changed.")
    raw = json.dumps(reviews, sort_keys=True, allow_nan=False).encode("ascii")
    if hashlib.sha256(raw).hexdigest() != REVIEWS_SHA256:
        raise ValueError("The full location review changed.")
    return measure(reviews)


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2, allow_nan=False))
