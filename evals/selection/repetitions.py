"""Reproduce the sample and measure blind agreement about repeated stories."""

import hashlib
import json
from pathlib import Path

from . import scale, supplement

PAIRS = Path(__file__).with_name("repetition-labels.json")
BANDS = (0, 10, 40, 100, 250, 600)


def _digest(text: str) -> bytes:
    return hashlib.sha256(f"photo-score-story-1/{text}".encode("ascii")).digest()


def trips() -> list[str]:
    earlier = list(supplement.VALIDATION_FOLDS)
    earlier.remove("ams")
    return earlier + list(supplement.manifest()) + list(scale.manifest())


def sample(key: str) -> list[int]:
    """Two one-based ranks from each range of within-album pair similarities."""
    positions = []
    for low, high in zip(BANDS[:-1], BANDS[1:], strict=True):
        indices = sorted(range(low, high), key=lambda j: _digest(f"position/{key}/{j}"))
        positions.extend(i + 1 for i in indices[:2])
    return positions


def indices(key: str, vision, pooled) -> list[tuple[int, int, int]]:
    """One-based cell numbers in file hash order, followed by the similarity rank."""
    import numpy as np

    if any(
        view.shape != (100, 100) or not np.isfinite(view).all()
        for view in (vision, pooled)
    ):
        raise ValueError("Both similarity matrices must cover the 100 photographs.")
    a, b = np.triu_indices(100, k=1)
    order = np.argsort(-(vision[a, b] + pooled[a, b]), kind="stable")
    return [
        (int(a[order[i - 1]]) + 1, int(b[order[i - 1]]) + 1, i) for i in sample(key)
    ]


def assignments() -> list[list[tuple[str, int, int]]]:
    """Each entry is a trip, a sample index and a first (0) or repeat (1) edit."""
    groups = [[], [], []]
    keys = sorted(trips(), key=lambda key: _digest(f"case/{key}"))
    for i, key in enumerate(keys):
        cells = sorted(range(10), key=lambda j: _digest(f"cell/{key}/{j}"))
        for n, j in enumerate(cells):
            groups[(i + n) % 3].append((key, j, 0))
            if n in (0, 9):
                groups[(i + (1 if n == 0 else 2)) % 3].append((key, j, 1))
    for n, group in enumerate(groups):
        group.sort(key=lambda t: _digest(f"show/{n}/{t[0]}/{t[1]}"))
    return groups


def validate(key: str, rows: list[list[int]], repeated: set[int]) -> None:
    if len(rows) != 10 or len({tuple(row[:2]) for row in rows}) != 10:
        raise ValueError("Expected ten different pairs on each trip.")
    for j, (row, rank) in enumerate(zip(rows, sample(key), strict=True)):
        if (
            len(row) != 4 + (j in repeated)
            or any(type(i) is not int for i in row)
            or not 1 <= row[0] < row[1] <= 100
            or row[2] != rank
            or not set(row[3:]) <= {0, 1, 2}
        ):
            raise ValueError(f"Invalid frame numbers, sample rank or labels in {key}.")


def labels(path: Path = PAIRS) -> dict[str, list[list[int]]]:
    """Frame A, frame B, rank, first judgment and sometimes a second judgment."""
    data = json.loads(path.read_text(encoding="utf-8"))
    repeated = {key: set() for key in trips()}
    if data.keys() != repeated.keys():
        raise ValueError("Expected only the 429 permitted training albums.")
    for group in assignments():
        for key, j, second in group:
            if second:
                repeated[key].add(j)
    for key, rows in data.items():
        validate(key, rows, repeated[key])
    return data


def agreement(data: dict[str, list[list[int]]]) -> dict:
    """Count all sampled pairs once, using repeat decisions only for agreement."""
    bands = {str(b): [0, 0, 0] for b in BANDS[1:]}
    table = [[0] * 3 for _ in range(3)]
    for rows in data.values():
        for _, _, rank, first, *extra in rows:
            limit = next(b for b in BANDS[1:] if rank <= b)
            bands[str(limit)][first] += 1
            if extra:
                table[first][extra[0]] += 1
    return {
        "first_by_band": bands,
        "repeat_table": table,
        "repeated": sum(map(sum, table)),
        "same_label": sum(table[i][i] for i in range(3)),
        "agree_repeated": sum(sum(row[1:]) for row in table[1:]),
        "agree_distinct": table[0][0],
    }


if __name__ == "__main__":
    print(json.dumps(agreement(labels()), indent=2))
