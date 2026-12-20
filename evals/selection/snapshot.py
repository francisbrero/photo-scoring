"""Rebuild public, aggregate-only recall curves from frozen offline reviews."""

import argparse
import json
import re
from itertools import combinations
from pathlib import Path

from evals.shoots import editor
from evals.shoots.projects import commitment
from photo_score.inference.local import apple, curator
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.comparison import saved_scores
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.selection import prioritize_groups, visual_groups

from .public import answers, inputs

METHODS = (
    "Apple Vision + Curator",
    "Apple Vision",
    "Curator",
    "Qwen · Portfolio",
    "Qwen · Standout",
    "Quick · Portfolio",
    "Quick · Standout",
    "Technical quality",
)

STUDIES = {
    "shoots": "shoots",
    "landscapes": "landscapes",
    "assignments": "assignments",
    "confirmation": "confirmation",
    "neighbors": "neighbors",
    "owners": "holdout",
    "frames": "frames",
    "bursts": "bursts",
    "dense": "dense",
}


# One-based positions in the pinned, hash-sorted inputs. These are failed
# reviews from the original run. A later successful retry cannot replace one
# when replaying it. Never silently accept an arbitrary partial cache.
QWEN_FAILURES: dict[tuple[str, str], tuple[int, ...]] = {
    ("shoots", "gallery"): (106,),
}


def curve(
    inputs: list[str],
    picks: list[str],
    order: list[str],
    failures: frozenset[str] = frozenset(),
) -> dict:
    report = evaluate_keepers(inputs, picks, order)
    if set(report.unscored_ids) != failures or report.recall is None:
        raise ValueError(
            "Curves require complete rankings except for logged failures, "
            "and independent choices."
        )
    keepers = set(picks)
    hits = [
        len(keepers.intersection(order[: len(inputs) * percent // 100]))
        for percent in range(5, 101, 5)
    ]
    metrics = {"hits": hits, "needed": report.min_review_for_90}
    if failures:
        metrics["unscored"] = len(failures)
    return metrics


Orders = dict[str, dict[str, list[str]]]


def rank(
    root: Path,
    images: list[ImageRecord],
    qwen_failures: frozenset[str] = frozenset(),
) -> Orders:
    """Replay both display modes without reading any reference decisions."""
    path = root / "eval.db"
    if not path.is_file():
        raise ValueError("Run the offline benchmarks first.")
    cache = Cache(path)
    scores = dict(saved_scores(images, cache))
    groups = visual_groups(images, cache)
    qwen_groups = groups
    if qwen_failures:
        scored = [p for p in images if p.image_id not in qwen_failures]
        # Rebuild groups on scored photos alone, just as in rank_photos.
        qwen_groups = visual_groups(scored, cache)
        qwen = dict(saved_scores(scored, cache))
        for name in METHODS:
            if name.startswith("Qwen"):
                scores.pop(name, None)
                if name in qwen:
                    scores[name] = qwen[name]
    missing = set(METHODS).difference(scores)
    if missing:
        raise ValueError(f"Missing complete scores for {sorted(missing)}.")
    plain = {
        m: sorted(sorted(scores[m]), key=scores[m].get, reverse=True) for m in METHODS
    }
    grouped = {
        m: prioritize_groups(order, qwen_groups if m.startswith("Qwen") else groups)[0]
        for m, order in plain.items()
    }
    return {"plain": plain, "grouped": grouped}


def snapshot(
    inputs: list[str],
    picks: list[str],
    orders: Orders,
    *,
    editorial: set[str] | None = None,
    qwen_failures: frozenset[str] = frozenset(),
) -> dict:
    summary = {"total": len(inputs), "picks": len(picks), "union": {}, "shared": {}}
    keepers = set(picks)
    if editorial is not None:
        if len(editorial) != len(inputs) * 3 // 10 or not editorial <= set(inputs):
            raise ValueError("Expected an independent selection at the same budget.")
        summary["editor"] = {"hits": len(editorial & keepers)}
    for mode, table in orders.items():
        summary[mode] = {
            name: curve(
                inputs,
                picks,
                order,
                qwen_failures if name.startswith("Qwen") else frozenset(),
            )
            for name, order in table.items()
        }
        if editorial is not None:
            comparison = {}
            for name, order in table.items():
                shared = editorial.intersection(order[: len(editorial)])
                comparison[name] = {
                    "shared": len(shared),
                    "common_hits": len(shared & keepers),
                }
            summary["editor"][mode] = comparison
        # Two methods can tie on recall while finding different picks. Save
        # the intersection sizes at each budget, never the individual IDs.
        pairs = {}
        for a, b in combinations(sorted(table), 2):
            pairs.setdefault(a, {})[b] = {"reviewed": [], "hits": []}
        reviewed = []
        hits = []
        for percent in range(5, 101, 5):
            n = len(inputs) * percent // 100
            shortlists = {name: set(order[:n]) for name, order in table.items()}
            for a, others in pairs.items():
                for b, counts in others.items():
                    shared = shortlists[a] & shortlists[b]
                    counts["reviewed"].append(len(shared))
                    counts["hits"].append(len(shared & keepers))
            # The union is an over-budget diagnostic, never a candidate.
            shown = set().union(*shortlists.values())
            reviewed.append(len(shown))
            hits.append(len(shown & keepers))
        summary["shared"][mode] = pairs
        summary["union"][mode] = {"reviewed": reviewed, "hits": hits}
    return summary


def travel_snapshot(inputs: list[str], picks: list[str], orders: Orders) -> dict:
    """Keep the recall curve against ten distinct from the five-slot edit."""
    if len(inputs) != 100 or len(picks) != 10:
        raise ValueError("A travel trial requires 100 photos and ten ordered picks.")
    summary = snapshot(inputs, picks, orders)
    strongest = set(picks[:5])
    for mode, table in orders.items():
        for name, order in table.items():
            summary[mode][name]["five_best_in_five"] = len(
                strongest.intersection(order[:5])
            )
    return summary


def suite(root: Path, study: str, *, freeze: bool = False) -> dict:
    photos = inputs(root, study)
    failures = {}
    orders = {}
    for name, members in photos.items():
        ids = sorted(p.image_id for p in members)
        failures[name] = frozenset(
            ids[i - 1] for i in QWEN_FAILURES.get((study, name), ())
        )
        orders[name] = rank(root, members, failures[name])
    if freeze:
        return {name: commitment(table) for name, table in orders.items()}
    choices = editor.saved_choices(study) if study in editor.CHOICES else None
    labels = answers(root, study)
    return {
        name: snapshot(
            [p.image_id for p in members],
            labels[name],
            orders[name],
            editorial=editor.selected(members, choices[name]) if choices else None,
            qwen_failures=failures[name],
        )
        for name, members in photos.items()
    }


def collect(*, freeze: bool = False, **paths: Path) -> dict:
    """Only accept the frozen collections. Save no file names, IDs or labels."""
    if not paths or not paths.keys() <= STUDIES.keys():
        raise ValueError("Provide data for a known study.")
    if not freeze and paths.keys() != STUDIES.keys():
        raise ValueError("The published report requires all study directories.")
    results = {}
    if not freeze:
        results["versions"] = {
            "Apple Vision": apple.revision(),
            "Curator": curator.REVISION,
            "Qwen": QwenLocalClient.model_version,
            "Quick": QuickClient.model_version,
        }
    for key, study in STUDIES.items():
        if key in paths:
            results[key] = suite(paths[key], study, freeze=freeze)
    return results


def serialize(data: dict) -> str:
    """Keep the saved curves diffable with one line per method or union."""
    formatted = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)
    return re.sub(
        r'\{\s+"(?:hits|reviewed)": \[[\d,\s]+\],\s+"(?:needed|hits)": '
        r'(?:null|\d+|\[[\d,\s]+\])(?:,\s+"(?:unscored|five_best_in_five)": \d+)?\s+\}',
        lambda match: json.dumps(json.loads(match[0])),
        formatted,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Hash all 16 orders per collection in the supplied studies without labels.",
    )
    for name in STUDIES:
        parser.add_argument("--" + name, type=Path, default=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        print(serialize(collect(**vars(args))))
    except ValueError as exc:
        parser.error(str(exc))
