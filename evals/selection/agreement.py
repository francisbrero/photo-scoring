# /// script
# requires-python = ">=3.11"
# dependencies = ["h5py==3.16.0", "numpy==2.4.6", "scipy==1.17.1"]
# ///
"""Measure limits of a shared shortlist using public annotations alone.

Reproduce with uv run evals/selection/agreement.py /path/to/summary-set.zip.
This standalone diagnostic never downloads images or reads the app cache.
"""

import hashlib
import json
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

DIGEST = "0b655587a113c8901beff8e1ee0392eb05a9d58f9e6ba75045e69ab924805771"
CITIES = ("Amsterdam", "Istanbul", "New York", "Paris", "Tokyo", "Venice")


def choices(archive: ZipFile, city: str) -> np.ndarray:
    import h5py

    names = [row["name"] for row in json.loads(archive.read(city + ".json"))]
    key = city.replace(" ", "") + "_humansummary.mat"
    with h5py.File(BytesIO(archive.read(key)), "r") as source:
        # MATLAB cell arrays of strings are two levels of references.
        rows = [
            {
                "".join(map(chr, source[pick][:].ravel()))
                for pick in source[row][:].ravel()
            }
            for row in source["humansummary"][:].ravel()
        ]
    if len(set(names)) != len(names) or not all(
        len(row) == 10 and row.issubset(names) for row in rows
    ):
        raise ValueError(f"{city} has ambiguous choices")
    return np.array([[name in row for name in names] for row in rows], dtype=int)


def minimum(cost, matrix, lower, upper) -> int:
    result = milp(
        cost,
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(matrix, lower, upper),
        options={"mip_rel_gap": 0.0},
    )
    if not result.success or result.mip_gap > 0:
        raise RuntimeError(result.message)
    rounded = np.rint(result.x).astype(int)
    totals = matrix @ rounded
    value = int(cost @ rounded)
    if (
        np.any(totals < lower)
        or np.any(totals > upper)
        or abs(value - result.fun) > 1e-6
    ):
        raise ValueError("Invalid integer solution")
    return value


def bounds(rows: np.ndarray) -> dict:
    """Optimize hits, satisfied summaries and reviews separately for one city."""
    count, size = rows.shape
    slots = size * 3 // 10
    votes = rows.sum(axis=0)
    # With all the answers, every vote counts equally for pooled recall.
    best_hits = int(sum(sorted(votes, reverse=True)[:slots]))
    # No access to the target summary. Average over uniform ties at the cutoff.
    expected = 0.0
    for target in rows:
        other = votes - target
        cutoff = sorted(other, reverse=True)[slots - 1]
        higher = other > cutoff
        tied = other == cutoff
        expected += target[higher].sum() + (slots - higher.sum()) * target[tied].mean()

    # Each first variable selects one photo. Each additional binary variable
    # claims success on a summary and then requires at least nine matches.
    constraints = np.block(
        [
            [rows, -9 * np.eye(count)],
            [np.ones((1, size)), np.zeros((1, count))],
        ]
    )
    best_count = -minimum(
        np.r_[np.zeros(size), -np.ones(count)],
        constraints,
        np.r_[np.zeros(count), slots],
        np.r_[np.full(count, 10), slots],
    )
    return {
        "photos": size,
        "summaries": count,
        "slots": slots,
        "held_out_hits": round(float(expected), 3),
        "max_hits": best_hits,
        "max_summaries_at_90": best_count,
        "min_slots_for_all": minimum(np.ones(size), rows, 9, 10),
    }


def main(filename: Path) -> None:
    data = filename.read_bytes()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Expected the pinned public summary-set.zip")
    with ZipFile(BytesIO(data)) as archive:
        results = {city: bounds(choices(archive, city)) for city in CITIES}
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
