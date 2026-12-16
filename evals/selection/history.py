"""Evaluate the frozen, chronological rating transfer without training the app."""

import argparse
import json
from collections import Counter
from math import sqrt
from pathlib import Path

from evals.shoots.projects import commitment
from evals.shoots.transfer import history_orders
from evals.triage.metrics import ranks
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.comparison import saved_scores
from photo_score.triage.keepers import evaluate_keepers

from .personalization import _z
from .public import answers, inputs
from .ranking import rank_collections

RATINGS = (
    "Apple Vision",
    "Curator",
    "Technical quality",
    "Quick · Standout",
    "Quick · Portfolio",
)
BLEND = "Apple Vision + Curator"
Scores = dict[str, dict[str, float]]


def features(scores: Scores, ids: list[str]):
    """Compute each album's midranks using that album alone."""
    import numpy as np

    columns = [ranks([scores[method][key] for key in ids]) for method in RATINGS]
    return _z(np.array(columns).T) / sqrt(len(columns))


def orders(earlier: Scores, picks: list[str], later: Scores) -> dict:
    """No later picks or presentation order are available at prediction time."""
    transferred = history_orders(
        sorted(earlier[BLEND]),
        picks,
        later[BLEND],
        lambda ids: features(earlier, ids),
        lambda ids: features(later, ids),
    )
    return {
        method: sorted(sorted(later[method]), key=later[method].get, reverse=True)
        for method in (BLEND, "Apple Vision", "Curator", "Quick · Portfolio")
    } | {"History": transferred[0], "shuffled": transferred[1:]}


def assess(ids: list[str], picks: list[str], predictions: dict) -> dict:
    """Use a fixed integer budget for every ranking, including controls."""
    actual = {
        method: evaluate_keepers(ids, picks, order).model_dump(
            include={"budget", "keeper_count", "unscored", "hits", "min_review_for_90"}
        )
        for method, order in predictions.items()
        if method != "shuffled"
    }
    hits = actual["History"]["hits"]
    controls = sorted(
        evaluate_keepers(ids, picks, order).hits for order in predictions["shuffled"]
    )
    if len(controls) != 999:
        raise ValueError("Expected 999 shuffled histories.")
    return actual | {
        "shuffled": {
            "histogram": dict(Counter(controls)),
            "at_least_as_good": sum(n >= hits for n in controls),
            "p95": controls[949],
        },
    }


def cached(root: Path, study: str, name: str, *, score: bool = False):
    photos: list[ImageRecord] = inputs(root, study)[name]
    if score:
        rank_collections(root, [(name, photos)], "quick", "portfolio")
        rank_collections(root, [(name, photos)], "apple-curator", "keepers")
    if not (root / "eval.db").is_file():
        raise ValueError("Run the three offline ratings first.")
    scores = dict(saved_scores(photos, Cache(root / "eval.db")))
    # Never evaluate a more convenient subset of a published shoot.
    if not {*RATINGS, BLEND} <= scores.keys():
        raise ValueError(
            f"{name} has missing predictions. Report the incomplete trial."
        )
    return scores


def run(
    past: str,
    past_data: Path,
    future: str,
    future_data: Path,
    *,
    score: bool,
    freeze: bool,
) -> dict:
    prior_study, prior_name = past.split("/")
    study, name = future.split("/")
    earlier = cached(past_data, prior_study, prior_name, score=score)
    later = cached(future_data, study, name, score=score)
    decisions = answers(past_data, prior_study)[prior_name]
    predictions = orders(earlier, decisions, later)
    digest = commitment(predictions)
    output = {"earlier": past, "later": future, "commitment": digest}
    if freeze:
        return output
    picks = answers(future_data, study)[name]
    return output | assess(sorted(later[BLEND]), picks, predictions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--past", required=True, metavar="STUDY/PROJECT")
    parser.add_argument("--past-data", required=True, type=Path)
    parser.add_argument("--future", required=True, metavar="STUDY/PROJECT")
    parser.add_argument("--future-data", required=True, type=Path)
    parser.add_argument(
        "--score", action="store_true", help="Fill missing offline reviews."
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Commit the orders before opening the later answer key.",
    )
    print(json.dumps(run(**vars(parser.parse_args())), indent=2))
