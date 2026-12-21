"""Replay a prospectively locked comparison of five-photo openings."""

import json
from collections import Counter
from pathlib import Path

from . import folder_sizes, opening_audit, repeatability, scale, seasons

BASELINE = "Scene coverage"
CANDIDATE = "Five together"
METHODS = (BASELINE, CANDIDATE)
MODEL_SHA256 = "cd83b2278113e9d276c8b9cfae18c39af4428d4bff747a3807af16eb55f6a49e"


def _read(name: str) -> dict:
    file = Path(__file__).with_name(f"joint-{name}.json")
    return json.loads(file.read_text(encoding="utf-8"))


def manifest() -> dict:
    """Check that the regions were held out and the photographers really are new."""
    trips = _read("trips")
    if not 1 <= len(trips) <= 12 or set(trips) != {
        f"z{i:03}" for i in range(84, 84 + len(trips))
    }:
        raise ValueError("Expected up to twelve new trips beginning with z084.")
    previous = seasons.previous() | seasons.training()[0]
    scale.validate_sources(trips, previous)
    reserve = {row["region"] for k, row in previous.items() if k.startswith("z")}
    counts = Counter(r["region"] for r in trips.values())
    if (
        len(counts) > 8
        or max(counts.values()) > 2
        or not counts.keys() <= reserve
        or any(int(r[:8], 16) % 5 for r in counts)
    ):
        raise ValueError(
            "Expected at most two trips from each of eight reserve regions."
        )
    extra = folder_sizes.manifest()
    used = {i for row in extra.values() for i in row["rows"]}
    digests = {
        row[field] for row in extra.values() for field in ("collection", "small")
    }
    if any(
        row["collection"] in digests or not used.isdisjoint(row["rows"])
        for row in trips.values()
    ):
        raise ValueError("Reused a photo from a folder-size trial.")
    return dict(sorted(trips.items()))


def references(keys: set[str]) -> tuple[dict, dict]:
    primary, repeats = _read("edits"), _read("repeats")
    if primary.keys() != keys or repeats.keys() != keys:
        raise ValueError("Expected the same trips in all three reference edits.")
    for key in keys:
        if set(primary[key]) != {"primary"} or set(repeats[key]) != {
            "same",
            "shuffled",
        }:
            raise ValueError("Expected primary, same and shuffled edits.")
        repeatability._check(primary[key]["primary"], 10)
        for cells in repeats[key].values():
            repeatability._check(cells, 30)
    return primary, repeats


def answers(keys: set[str]) -> dict:
    primary, others = references(keys)
    return {
        k: row | {name: cells[:10] for name, cells in others[k].items()}
        for k, row in primary.items()
    }


def _pairs(items: list, first: list[int]) -> set[tuple[int, int]]:
    """One-based digest positions of distinct unordered pairs among the first five."""
    if not isinstance(items, list):
        raise ValueError("Expected a list of close pairs.")
    pairs = set()
    for pair in items:
        repeatability._check(pair, 2)
        i, j = pair
        if i >= j or i not in first or j not in first or (i, j) in pairs:
            raise ValueError(
                "Expected unique pairs in ascending order inside the five."
            )
        pairs.add((i, j))
    return pairs


def compare(orders: dict, edits: dict) -> dict:
    """Use one fixed photo order and count each initial photo against the budget."""
    if not orders or orders.keys() != edits.keys():
        raise ValueError("Missing or unexpected trips.")
    ids = {k: [f"{k}/{n:03}" for n in range(1, 101)] for k in sorted(orders)}
    ranked = {m: {} for m in METHODS}
    close = {m: {} for m in METHODS}
    for k, row in orders.items():
        if set(row) != {"orders", "pairs"} or any(
            set(item) != set(METHODS) for item in row.values()
        ):
            raise ValueError("Expected both rankings and both pair lists.")
        pairs = {}
        for m in METHODS:
            cells = row["orders"][m]
            repeatability._check(cells, 100)
            ranked[m][k] = [ids[k][i - 1] for i in cells]
            pairs[m] = _pairs(row["pairs"][m], cells[:5])
            close[m][k] = len(pairs[m])
        if not pairs[CANDIDATE] <= pairs[BASELINE]:
            raise ValueError("The opening introduced a prohibited close pair.")
        shared = set(row["orders"][CANDIDATE][:5]) & set(row["orders"][BASELINE][:5])
        if any(set(pair) <= shared for pair in pairs[BASELINE] - pairs[CANDIDATE]):
            raise ValueError("A shared pair has inconsistent grades.")
    result = opening_audit.compare_short_edits(
        ids, ranked, edits, close, baseline=BASELINE, candidate=CANDIDATE, prefix=30
    )
    result["changes"] = opening_audit.changes(
        result["scores"], baseline=BASELINE, candidate=CANDIDATE, seed=20261221
    )
    return result


def frozen() -> dict:
    trips = manifest()
    return compare(_read("orders"), answers(set(trips)))


if __name__ == "__main__":
    print(json.dumps(frozen(), indent=2))
