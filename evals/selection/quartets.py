"""Audit ratings from independently permuted sheets of four-way choices."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import highlight_model

LETTERS = "ABCD"


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"quartet-v1/{text}".encode()).digest()


def groups(key: str) -> list[list[int]]:
    frames = sorted(range(1, 101), key=lambda j: _digest(f"{key}/draw/{j}"))
    return [frames[j : j + 4] for j in range(0, 100, 4)]


def layout(trips: list[str], reviewer: int) -> list[tuple[str, int, list[int]]]:
    """Rows as shown. Group identifiers are one-based, independent of order."""
    if (
        not trips
        or len(set(trips)) != len(trips)
        or type(reviewer) is not int
        or reviewer not in (0, 1)
    ):
        raise ValueError("Expected distinct trips and one of the two reviewers.")
    rows = [
        (key, j, row[::-1] if reviewer else row)
        for key in trips
        for j, row in enumerate(groups(key), 1)
    ]
    return sorted(rows, key=lambda x: _digest(f"{x[0]}/{x[1]}/order/{reviewer}"))


def decode(token: str, reviewer: int) -> tuple[int, int]:
    """Map two displayed letters back to the original positions."""
    if (
        type(reviewer) is not int
        or reviewer not in (0, 1)
        or not isinstance(token, str)
        or len(token) != 2
        or token[0] == token[1]
        or set(token) - set(LETTERS)
    ):
        raise ValueError("Choose different photos for favorite and first cut.")
    letters = LETTERS[::-1] if reviewer else LETTERS
    return letters.index(token[0]), letters.index(token[1])


def adjust(order: list[int], votes: dict[int, int]) -> list[int]:
    """Votes are the sum of two signed votes. Compare twice the shifted rank."""
    if (
        len(order) != 100
        or any(type(i) is not int for i in order)
        or set(order) != set(range(1, 101))
        or set(order) != votes.keys()
        or any(type(v) is not int or abs(v) > 2 for v in votes.values())
    ):
        raise ValueError("Expected all 100 frame identifiers and vote sums.")
    ranks = {f: i for i, f in enumerate(order, 1)}
    return order[:15] + sorted(order[15:], key=lambda f: 2 * ranks[f] - 15 * votes[f])


def qualifies(n: int, best: int, cut: int, results: dict) -> bool:
    app, adjusted, control = (results[k] for k in ("app", "votes", "cyclic"))
    return bool(
        n
        and 5 * best >= 3 * n
        and 20 * cut >= 9 * n
        and all(a > b for a, b in zip(adjusted["edit"], app["edit"], strict=True))
        and adjusted["hits"] >= 10 + max(app["hits"], control["hits"])
    )


def evaluate(answers: dict, app: dict, refs: dict) -> dict:
    if not refs or answers.keys() != refs.keys() or app.keys() != refs.keys():
        raise ValueError(
            "The answers, controls and references must cover the same trips."
        )
    n = best = cut = double = reversed_votes = 0
    freq = [[[0] * 4, [0] * 4] for _ in range(2)]
    checks = [
        dict(groups=0, app=0, first=0, second=0, missed=0, recovered_by_both=0)
        for _ in range(2)
    ]
    orders = {}
    for key in refs:
        tokens = answers[key]
        if (
            not isinstance(tokens, list)
            or len(tokens) != 2
            or any(not isinstance(s, str) or len(s) != 50 for s in tokens)
        ):
            raise ValueError("Each reviewer must give 25 complete judgments per trip.")
        order = app[key]
        votes = {}
        cyclic = {}
        for j, row in enumerate(groups(key)):
            raw = [s[2 * j : 2 * j + 2] for s in tokens]
            a, b = [decode(t, i) for i, t in enumerate(raw)]
            n += 1
            best += a[0] == b[0]
            cut += a[1] == b[1]
            double += a == b
            reversed_votes += a == b[::-1]
            for i, token in enumerate(raw):
                for h, c in enumerate(token):
                    freq[i][h][LETTERS.index(c)] += 1
            for pos, f in enumerate(row):
                votes[f] = sum(int(u == pos) - int(v == pos) for u, v in (a, b))
                cyclic[row[(pos + 1) % 4]] = votes[f]
            for item, editor in zip(checks, ("first", "second"), strict=True):
                keep = set(refs[key][editor][:10]) & set(row)
                missed = keep - set(order[:30])
                item["missed"] += len(missed)
                item["recovered_by_both"] += a[0] == b[0] and row[a[0]] in missed
                if len(keep) == 1:
                    item["groups"] += 1
                    item["app"] += min(row, key=order.index) in keep
                    item["first"] += row[a[0]] in keep
                    item["second"] += row[b[0]] in keep
        orders[key] = dict(
            app=order, votes=adjust(order, votes), cyclic=adjust(order, cyclic)
        )
    summary = highlight_model.compare_orders(orders, refs, ("app", "votes", "cyclic"))[
        "30"
    ]
    return dict(
        groups=n,
        favorite=best,
        cut=cut,
        both=double,
        reversed=reversed_votes,
        positions=freq,
        by_edit=checks,
        results=summary,
        eligible=qualifies(n, best, cut, summary),
    )


def replay() -> dict:
    def read(name: str) -> dict:
        return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))

    app = {k: r["app"] for k, r in read("highlight-pilot.json").items()}
    output = evaluate(read("quartet-votes.json"), app, highlight_model.pilot())
    control = output["results"]["app"]
    if control["denom"] != 640 or control["hits"] != 542 or output["groups"] != 800:
        raise ValueError("Expected the frozen 32-trip pilot.")
    return output


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
