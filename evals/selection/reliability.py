"""Reproduce the fixed-order AI edit study without models, photos or a network."""

import argparse
import hashlib
import json
from collections import Counter
from itertools import permutations
from pathlib import Path

import numpy as np

from . import expansion
from .repeatability import _check

HERE = Path(__file__).parent
ORDERS = HERE / "reliability-orders.json"
EDITS = HERE / "reliability-edits.json"


def sample() -> list[str]:
    def digest(key: str) -> bytes:
        return hashlib.sha256(f"repeatability-v1/{key}".encode()).digest()

    return sorted(expansion.choices(), key=digest)[:16]


def totals(pairs) -> dict[str, int]:
    """The first list is the ten-photo reference, the second is a ranking."""
    counts: Counter[str] = Counter()
    for target, ranking in pairs:
        matches = len(set(target[:10]).intersection(ranking[:30]))
        counts.update(
            edits=1,
            best_five=len(set(target[:5]).intersection(ranking[:5])),
            shared_ten=len(set(target[:10]).intersection(ranking[:10])),
            hits=matches,
            passed=int(matches >= 9),
        )
    return dict(counts)


def by_votes(votes: np.ndarray, app: list[int]) -> list[int]:
    """Higher vote counts first. Preserve the withheld app order within ties."""
    return sorted(app, key=lambda i: -votes[i - 1])


def _check_panel(panel: list[list[int]]) -> None:
    if len(panel) != 12:
        raise ValueError("Expected twelve independent edits.")
    for edit in panel:
        _check(edit, 30)


def compare(original: list[int], panel: list[list[int]], app: list[int]) -> dict:
    # Only the minimum-size calculation requires SciPy.
    from . import agreement

    _check(original, 10)
    _check(app, 100)
    _check_panel(panel)
    picked = np.zeros((len(panel), 100), dtype=int)
    picked[np.arange(len(panel))[:, None], np.array(panel)[:, :10] - 1] = 1
    votes = picked.sum(axis=0)
    reviewed = votes[np.array(app[:30]) - 1]
    return {
        "another_edit": totals(permutations(panel, 2)),
        "app": totals((edit, app) for edit in panel),
        "other_eleven": totals(
            (edit, by_votes(votes - row, app))
            for edit, row in zip(panel, picked, strict=True)
        ),
        "original_vs_repeat": totals((original, edit) for edit in panel),
        "original_vs_app": totals([(original, app)]),
        "original_vs_twelve": totals([(original, by_votes(votes, app))]),
        "distinct_frames": {
            "picked": int((votes > 0).sum()),
            "unanimous": int((votes == 12).sum()),
            "app_found_unanimous": int((reviewed == 12).sum()),
            "app_found_picked": int((reviewed > 0).sum()),
        },
        "compatibility": agreement.bounds(picked),
    }


def paired_gap(trips: dict) -> dict:
    """Keep all directed comparisons from each trip together when resampling."""
    differences = []
    for row in trips.values():
        other, app = row["another_edit"], row["app"]
        differences.append(
            10 * (other["hits"] / other["edits"] - app["hits"] / app["edits"])
        )
    rng = np.random.default_rng(20261220)
    sample_means = rng.choice(differences, size=(20_000, len(differences))).mean(axis=1)
    return {
        "percentage_points": round(float(np.mean(differences)), 2),
        "interval_95": np.percentile(sample_means, [2.5, 97.5]).round(2).tolist(),
    }


def study(orders: Path) -> tuple[dict, dict]:
    keys = sample()
    edits = json.loads(EDITS.read_text(encoding="utf-8"))
    ranks = json.loads(orders.read_text(encoding="utf-8"))
    if set(keys) != edits.keys() or not set(keys).issubset(ranks):
        raise ValueError("Expected all sixteen fixed study trips.")
    return {key: edits[key] for key in keys}, ranks


def context_review(orders: Path = ORDERS) -> dict:
    """Check the same membership changes against edits excluded from all fits."""
    from . import context_audit

    rows, changes = context_audit.load_changes()
    edits, ranks = study(orders)
    result = {}
    for key, panel in edits.items():
        order = rows[key]
        _check(ranks[key], 100)
        before = set(ranks[key][:30])
        if before != set(order[:30]):
            raise ValueError(f"{key} has a different baseline shortlist.")
        _check_panel(panel)
        targets = [set(edit[:10]) for edit in panel]
        for name, swaps in {"app": {}, **changes}.items():
            after = set(order[:15] + context_audit.apply(order, swaps.get(key, [])))
            hits = [len(after & target) for target in targets]
            counts = result.setdefault(name, Counter())
            counts.update(
                changed=len(after - before),
                edits=len(targets),
                hits=sum(hits),
                gained=sum(len((after - before) & target) for target in targets),
                lost=sum(len((before - after) & target) for target in targets),
                passed=sum(n >= 9 for n in hits),
                all_passed=int(min(hits) >= 9),
                distinct=len(after & set.union(*targets)),
                unanimous=len(after & set.intersection(*targets)),
            )
    return result


def run(orders: Path = ORDERS) -> dict:
    original = expansion.choices()
    edits, ranks = study(orders)
    keys = list(edits)
    trips = {
        key: compare(original[key]["primary"], edits[key], ranks[key]) for key in keys
    }
    summary = {}
    for test in trips[keys[0]]:
        if test == "compatibility":
            continue
        sums: Counter[str] = Counter()
        for row in trips.values():
            sums.update(row[test])
        summary[test] = dict(sums)
    limits = [row["compatibility"] for row in trips.values()]
    summary["compatibility"] = {
        "max_hits": sum(row["max_hits"] for row in limits),
        "max_edits_at_nine": sum(row["max_summaries_at_90"] for row in limits),
        "trips_possible": sum(row["min_slots_for_all"] <= 30 for row in limits),
        "slots_needed_on_hardest_trip": max(row["min_slots_for_all"] for row in limits),
    }
    summary["another_edit_minus_app"] = paired_gap(trips)
    return {"summary": summary, "trips": trips}


def gallery(destination: Path, orders: Path = ORDERS) -> None:
    """Make an offline visual check using the exact same numbered cells."""
    from . import editor, editor_gallery, expansion_albums

    panels = json.loads(EDITS.read_text(encoding="utf-8"))
    ranks = json.loads(orders.read_text(encoding="utf-8"))
    manifest = expansion_albums.manifest()
    folders = expansion_albums.folders(
        expansion_albums.EXPANSION, {k: manifest[k] for k in sample()}
    )
    albums = []
    for key, frames in editor.load_trips(folders).items():
        ids = sorted(p.image_id for p in frames)
        _check(ranks[key], 100)
        panel = panels[key]
        _check_panel(panel)
        choices = [editor.reference(ids, edit[:10]) for edit in panel]
        item = editor_gallery.album(
            key,
            frames,
            choices[0],
            {"SigLIP + Qwen · Development": [ids[i - 1] for i in ranks[key]]},
            panel=choices,
            preview_size=400,
        )
        albums.append(item)
    editor_gallery.write_gallery(
        destination,
        albums,
        "Development study. Twelve independent AI edits per album, all in the "
        "same photo order. Every app ranking was fitted without this album’s "
        "fold. The edit selector changes only the reference.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders", type=Path, default=ORDERS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--context",
        action="store_true",
        help="Replay changes to the last fifteen slots against the twelve edits.",
    )
    mode.add_argument(
        "--gallery", type=Path, help="Embed local previews in a new HTML file."
    )
    args = parser.parse_args()
    result = context_review(args.orders) if args.context else run(args.orders)
    if args.gallery:
        gallery(args.gallery, args.orders)
    print(json.dumps(result, indent=2))
