"""Replay independent preferences and repeats on the changed openings."""

import json
from pathlib import Path

from . import validation_screen


def _check_repeat(pair: list[int], picks: list[int]) -> None:
    if (
        not isinstance(pair, list)
        or not all(type(v) is int for v in pair)
        or (
            pair != [0]
            and (
                len(pair) != 3
                or pair[0] not in (1, 2)
                or pair[1] >= pair[2]
                or not set(pair[1:]) <= set(picks)
            )
        )
    ):
        raise ValueError(
            "A repeat must identify two different photos within its own edit."
        )


def summarize(rows: dict) -> dict:
    table = [[0] * 3 for _ in range(3)]
    first, second = [0] * 3, [0] * 3
    repeats = [0, 0]
    same_pair = [0, 0]
    substitutes = [0, 0]
    for before, after, reviews in rows.values():
        for group in (before, after):
            if (
                not isinstance(group, list)
                or len(group) != 5
                or not all(type(i) is int and 1 <= i <= 100 for i in group)
                or len(set(group)) != 5
            ):
                raise ValueError(
                    "Expected five different photos from a 100-photo trip."
                )
        changed = set(before) != set(after)
        if not isinstance(reviews, list) or len(reviews) != (2 if changed else 0):
            raise ValueError("Only changed sets receive two reviews.")
        if not changed:
            continue
        for choice, a, b, side in reviews:
            if (
                type(choice) is not int
                or choice not in (-1, 0, 1)
                or type(side) is not int
                or side not in (0, 1)
            ):
                raise ValueError("Invalid preference or presentation order.")
            _check_repeat(a, before)
            _check_repeat(b, after)
        x, y = reviews
        if x[-1] == y[-1]:
            raise ValueError("Each set must be presented first once.")
        # Choice -1 is the last column, a tie. Choice 0 is the release.
        table[x[0]][y[0]] += 1
        first[x[0]] += 1
        second[y[0]] += 1
        for j in (0, 1):
            left, right = x[j + 1], y[j + 1]
            grade = min(left[0], right[0])
            repeats[j] += int(grade > 0)
            same_pair[j] += int(grade > 0 and left[1:] == right[1:])
            substitutes[j] += int(grade == 2)
    return dict(
        total=len(rows),
        changed=sum(first),
        first=first,
        second=second,
        table=table,
        repeats=repeats,
        same_pair=same_pair,
        substitutes=substitutes,
    )


def replay() -> dict:
    here = Path(__file__).parent
    data = json.loads((here / "joint-review.json").read_text())
    other = {
        f"{kind}{i + 1:03}" for kind, n in [("u", 96), ("v", 192)] for i in range(n)
    }
    before = validation_screen.reference_order()
    proposed = json.loads((here / "rank-fusion-sets-orders.json").read_text())[
        "all-median-spacing-1.0"
    ]
    if data.keys() != before.keys() | other or proposed.keys() != before.keys():
        raise ValueError("Expected every trip in the comparison.")
    for key in before:
        if data[key][:2] != [before[key][:5], proposed[key][0][:5]]:
            raise ValueError(f"Different opening on {key}.")
    return {
        "development": summarize({k: data[k] for k in before}),
        "training": summarize({k: data[k] for k in other}),
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
