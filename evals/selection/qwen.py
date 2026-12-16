"""Count the contribution of the model alone using paired, full-precision reviews."""

import argparse
import json
from pathlib import Path

from evals.triage.unblended import recover
from photo_score.config import get_default_config
from photo_score.inference.local import curator
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import rating
from photo_score.triage.selection import saved_rating

from .public import answers, inputs


def orders(records: list[ImageRecord], cache: Cache) -> dict[str, list[str]]:
    """Retain every scored frame, omitting only the specific unavailable rating."""
    reducer = ScoringReducer(get_default_config())
    scores = {"Qwen Standout": {}, "Model alone": {}, "Curator": {}}
    for r in records:
        r.require_current()
        key = r.image_id
        appeal = saved_rating(key, cache, (curator.MODEL, curator.REVISION))
        if appeal is not None:
            scores["Curator"][key] = appeal

        quick = cache.get_attributes(key, QuickClient.model_name, "quick-v3")
        ai = cache.get_attributes(key, QwenLocalClient.model_name, "local-review-v5")
        if ai is None:
            continue
        result = reducer.compute_scores(key, r.relative_path, ai)
        scores["Qwen Standout"][key] = rating(result, "standout")
        if quick is None:
            continue
        try:
            # A uniform or nearly featureless preview gets an explicit
            # estimates-only review. It can still invert to whole points.
            review = cache.get_inference(
                key, QwenLocalClient.model_name, "local-review-v5"
            )
            critique = review.raw_response.get("critique") if review else None
            if (
                not isinstance(critique, str)
                or not critique.strip()
                or "Local AI was skipped." in critique
            ):
                continue
            model = recover(quick, ai)
        except ValueError:
            continue
        result = reducer.compute_scores(key, r.relative_path, model)
        scores["Model alone"][key] = rating(result, "standout")

    return {
        method: sorted(sorted(values), key=values.get, reverse=True)
        for method, values in scores.items()
    }


def run(root: Path, study: str) -> dict:
    images = inputs(root, study)
    if not (root / "eval.db").is_file():
        raise ValueError("Cache the Quick, Qwen and Curator results first.")
    cache = Cache(root / "eval.db")
    rankings = {name: orders(pool, cache) for name, pool in images.items()}
    labels = answers(root, study)
    return {
        name: {
            method: evaluate_keepers(
                [r.image_id for r in pool], labels[name], order
            ).model_dump(
                include={
                    "keeper_count",
                    "budget",
                    "hits",
                    "unscored",
                    "min_review_for_90",
                }
            )
            for method, order in rankings[name].items()
        }
        for name, pool in images.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument(
        "--study",
        choices=(
            "dev",
            "holdout",
            "shoots",
            "landscapes",
            "assignments",
            "confirmation",
            "neighbors",
            "bursts",
            "burst-dev",
            "frames",
        ),
        required=True,
    )
    args = parser.parse_args()
    print(json.dumps(run(args.data, args.study), indent=2))
