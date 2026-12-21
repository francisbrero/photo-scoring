"""Sample competing frames within promising photographs. See FINALISTS.md."""

import hashlib
from collections import Counter
from itertools import combinations

from . import repeatability, stories


def _digest(trip: str, pair: tuple[int, int], suffix: str) -> bytes:
    a, b = pair
    return hashlib.sha256(f"finalists-v1/{trip}/{a}/{b}/{suffix}".encode()).digest()


def pilot_order(keys: list[str]) -> list[str]:
    return sorted(
        keys,
        key=lambda k: hashlib.sha256(f"finalists-v1/{k}/pilot".encode()).digest(),
    )


def sample(trip: str, similarities, edits: dict[str, list[int]]) -> list[stories.Pair]:
    """Draw candidates using only training edits and original image features."""
    import numpy as np

    if set(edits) != {"first", "second", "third", "fourth"}:
        raise ValueError("Expected the four training edits.")
    for row in edits.values():
        repeatability._check(row, 30)
    previous = stories.sample(trip, similarities)
    excluded = {tuple(sorted((p.left, p.right))) for p in previous}
    views = np.asarray(similarities, dtype=np.float16).astype(np.float64)

    def paired(limit):
        return {
            pair
            for row in edits.values()
            for pair in combinations(sorted(row[:limit]), 2)
        }

    first, first_ten = paired(5), paired(10)
    tens = {v for row in edits.values() for v in row[:10]}
    pool = {v for row in edits.values() for v in row}
    eligible = [
        (a, b)
        for a, b in combinations(sorted(pool), 2)
        if (a in tens or b in tens) and (a, b) not in excluded
    ]

    def digest(pair, suffix):
        return _digest(trip, pair, suffix)

    eligible.sort(key=lambda pair: digest(pair, "draw"))
    common = [pair for pair in eligible if set(pair) <= tens]
    boundary = [pair for pair in eligible if not set(pair) <= tens]

    def by_mean(indices):
        mean = views[indices].mean(0)
        return sorted(eligible, key=lambda p: -mean[p[0] - 1, p[1] - 1])

    common.sort(key=lambda p: (p not in first, p not in first_ten))
    strata = [
        ("opening", 6, common),
        ("appearance", 5, by_mean(list(range(6)))),
        ("subject", 5, by_mean([6, 7, 9])),
        ("alternatives", 4, boundary),
    ]
    chosen = {}
    uses = Counter()
    for name, count, candidates in strata:
        for cap in range(3, 21):
            for pair in candidates:
                a, b = pair
                if pair in chosen or max(uses[a], uses[b]) >= cap:
                    continue
                uses.update(pair)
                if digest(pair, "side")[0] < 128:
                    a, b = b, a
                chosen[pair] = stories.Pair(a, b, name)
                count -= 1
                if count == 0:
                    break
            if count == 0:
                break
        if count:
            raise ValueError(f"Too few eligible pairs in {trip}.")
    return [chosen[p] for p in sorted(chosen, key=lambda p: digest(p, "order"))]


def validate(
    key: str, values: list, edits: dict[str, list[int]], previous: list
) -> None:
    """Check that pairs, sampling groups and reviewer codes describe this trip."""
    a, b, groups, first, second = values
    if len(a) != 20 or len(b) != 20 or Counter(groups) != Counter(o=6, v=5, s=5, a=4):
        raise ValueError(f"Unexpected sample on {key}.")
    if len(first) != 40 or len(second) != 40:
        raise ValueError(f"Incomplete reviews on {key}.")
    seen = {tuple(sorted(row)) for row in zip(*previous[:2], strict=True)}
    ten = {f for row in edits.values() for f in row[:10]}
    pool = {f for row in edits.values() for f in row}
    last_order = b""
    for x, y, label in zip(a, b, groups, strict=True):
        if type(x) is not int or type(y) is not int or x == y:
            raise ValueError(f"Invalid frame number on {key}.")
        pair = tuple(sorted((x, y)))
        if pair in seen or not {x, y} <= pool:
            raise ValueError(f"Repeated or ineligible pair on {key}.")
        order = _digest(key, pair, "order")
        if order <= last_order or (x > y) != (_digest(key, pair, "side")[0] < 128):
            raise ValueError(f"Incorrect display order on {key}.")
        last_order = order
        overlap = len({x, y} & ten)
        if (
            not overlap
            or (label == "o" and overlap != 2)
            or (label == "a" and overlap != 1)
        ):
            raise ValueError(f"Invalid competitors on {key}.")
        seen.add(pair)


def summarize(rows: dict[str, list], *, pilot: bool = False) -> dict:
    from . import story_audit, votes

    edits = votes.training()
    order = pilot_order(sorted(edits))
    if pilot:
        order = order[:24]
    if set(order) != set(rows):
        raise ValueError("Unexpected training trips.")
    previous = story_audit._load("story-votes.json")
    groups = {"pilot": [], "additional": [], "all": []}
    names = {"o": "opening", "v": "appearance", "s": "subject", "a": "alternatives"}
    for index, key in enumerate(order):
        validate(key, rows[key], edits[key], previous[key])
        _, _, labels, a, b = rows[key]
        for j, label in enumerate(labels):
            item = a[2 * j : 2 * j + 2], b[2 * j : 2 * j + 2]
            groups["pilot" if index < 24 else "additional"].append(item)
            groups["all"].append(item)
            groups.setdefault(names[label], []).append(item)
    return {
        label: stories.agreement(*zip(*data, strict=True))
        for label, data in groups.items()
        if data
    }


if __name__ == "__main__":
    import json
    from pathlib import Path

    source = Path(__file__).with_name("finalist-votes.json")
    print(json.dumps(summarize(json.loads(source.read_text())), indent=2))
