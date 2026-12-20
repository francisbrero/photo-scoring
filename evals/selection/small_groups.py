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


def verify_from_cache() -> None:
    """Check all saved group assignments against the four local encoders."""
    import numpy as np

    from . import fit_coverage as fit

    data = fit.fit_contenders.development()
    samples = {k: data[k] for k in KEYS}
    expected = partitions()
    for key, images in fit.images(samples).items():
        views = images.views(fit.fit_visual.vectors(key, samples[key]))
        scores = np.stack([views[i] @ views[i].T for i in (0, 1, 2, 4)])
        if partition(key, scores) != expected[key]:
            raise ValueError(f"Different partition for {key}.")


def combine(groups: list[int], votes: list[list[int]]) -> list[int]:
    """Recover 5, 15 and 30 photos from successive levels of support."""
    repeatability._check(groups, 100)
    if not isinstance(votes, list) or len(votes) != 5:
        raise ValueError("Expected five groups of twenty.")
    for row in votes:
        repeatability._check(row, 6)
        if max(row) > 20:
            raise ValueError("Group positions run from 1 to 20.")
    return [
        groups[20 * i + index - 1]
        for lo, hi in ((0, 1), (1, 3), (3, 6))
        for i, row in enumerate(votes)
        for index in row[lo:hi]
    ]


def selections() -> dict:
    file = Path(__file__).with_name("group-edits.json")
    data = json.loads(file.read_text(encoding="utf-8"))
    parts = partitions()
    if data.keys() != parts.keys() or any(
        set(row) != set(METHODS) for row in data.values()
    ):
        raise ValueError("Expected all trips and both sets of judgments.")
    return {
        method: {key: combine(parts[key][method], data[key][method]) for key in KEYS}
        for method in METHODS
    }


def compare() -> dict:
    """Compare with both original references on the common non-pilot sample."""
    from . import validation_screen

    references = repeatability.development_edits()
    control = validation_screen.reference_order()
    totals = {}
    for method, ranks in {"release": control, **selections()}.items():
        result = {}
        for n in (5, 15, 30):
            by_editor = dict.fromkeys(validation_screen.EDITORS, 0)
            gained = lost = passed = both = 0
            for key in KEYS:
                before = set(control[key][:n])
                proposed = set(ranks[key][:n])
                passing = 0
                for name in by_editor:
                    reference = set(references[key][name][:n])
                    hits = len(reference & proposed)
                    by_editor[name] += hits
                    passing += hits >= 9
                    gained += len(reference & (proposed - before))
                    lost += len(reference & (before - proposed))
                passed += passing
                both += passing == 2
            result[n] = dict(
                hits=sum(by_editor.values()),
                by_editor=by_editor,
                gained=gained,
                lost=lost,
            )
            if n == 30:
                result[n].update(edits_at_nine=passed, trips_both_at_nine=both)
        totals[method] = result
    return totals


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-from-cache", action="store_true")
    args = parser.parse_args()
    if args.verify_from_cache:
        verify_from_cache()
    print(json.dumps(compare(), indent=2))
