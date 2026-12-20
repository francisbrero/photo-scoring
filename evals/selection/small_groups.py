"""Reproduce the two small-group edits without opening test albums."""

import hashlib
import json
from pathlib import Path

from . import repeatability, supplement

KEYS = tuple(k for k in supplement.VALIDATION_FOLDS if k != "ams")
METHODS = ("shuffle", "similar")


def digest(value: str) -> bytes:
    return hashlib.sha256(value.encode()).digest()


def _shuffle(name: str) -> list[int]:
    return sorted(range(100), key=lambda i: digest(f"{name}/{i}"))


def partition(key: str, similarities) -> dict[str, list[int]]:
    """Each successive twenty positions are one independent group."""
    import numpy as np

    views = np.asarray(similarities, dtype=np.float16)
    if views.shape != (4, 100, 100) or not np.isfinite(views).all():
        raise ValueError("Expected four complete similarity matrices.")
    kernel = np.rint(1024 * views.astype(np.float32)).astype(np.int32).sum(0)
    np.fill_diagonal(kernel, 0)
    if not np.array_equal(kernel, kernel.T):
        raise ValueError("Expected symmetric similarities.")
    group = np.arange(100) // 20
    same = group[:, None] == group
    best, total = None, None
    for seed in range(4):
        order = _shuffle(f"group/{key}/start/{seed}")
        while True:
            pairs = kernel[np.ix_(order, order)]
            scores = pairs.reshape(100, 5, 20).sum(2)
            move = scores[:, group] - scores[np.arange(100), group, None]
            # Each independent move counts the other frame in its destination.
            gain = move + move.T - 2 * pairs
            gain[same] = 0
            i, j = divmod(int(gain.argmax()), 100)
            if gain[i, j] <= 0:
                break
            order[i], order[j] = order[j], order[i]
        value = pairs[same].sum()
        if total is None or value > total:
            best, total = order, value
    result = {}
    for method, order in zip(
        METHODS, (_shuffle(f"group/{key}/control"), best), strict=True
    ):
        result[method] = [
            j + 1
            for i in range(0, 100, 20)
            for j in sorted(
                order[i : i + 20], key=lambda j: digest(f"display/{key}/{method}/{j}")
            )
        ]
    return result


def partitions() -> dict:
    file = Path(__file__).with_name("group-partitions.json")
    data = json.loads(file.read_text(encoding="utf-8"))
    if data.keys() != set(KEYS):
        raise ValueError("Unexpected group experiment sample.")
    for row in data.values():
        if set(row) != set(METHODS):
            raise ValueError("Expected both partitions.")
        for cells in row.values():
            repeatability._check(cells, 100)
    return data


def tasks(editor: int) -> list[tuple[str, str, int]]:
    """Give each editor one partition per trip. Two groups per page."""
    if editor not in (0, 1):
        raise ValueError("Expected editor zero or one.")
    keys = sorted(KEYS, key=lambda k: digest(f"album/{k}"))
    result = []
    for round_id in range(5):
        rows = []
        for i, key in enumerate(keys):
            method = METHODS[(i + editor) % 2]
            order = sorted(range(5), key=lambda j: digest(f"round/{editor}/{key}/{j}"))
            rows.append((key, method, order[round_id]))
        rows.sort(key=lambda t: digest(f"page/{editor}/{round_id}/{t[0]}"))
        if result and result[-1][0] == rows[0][0]:
            rows[0], rows[1] = rows[1], rows[0]
        result.extend(rows)
    return result
