"""Isolate the model's aesthetic judgments from saved v5 reviews, offline."""

import argparse
import json
from math import isclose
from pathlib import Path
from tempfile import TemporaryDirectory

from photo_score.config import get_default_config
from photo_score.inference.local.qwen_client import QwenLocalClient
from photo_score.inference.quick import QuickClient
from photo_score.inference.schemas import AestheticResponse, TechnicalResponse
from photo_score.scoring.reducer import ScoringReducer
from photo_score.storage.cache import Cache
from photo_score.storage.models import NormalizedAttributes
from photo_score.triage.local import CRITERIA, rating

from .dataset import SPLITS, records
from .metrics import summarize, write_scores


def recover(
    quick: NormalizedAttributes, local: NormalizedAttributes
) -> NormalizedAttributes:
    """Invert the equal-weight average on unrounded attributes, never on a CSV score."""
    if quick.image_id != local.image_id or (
        quick.model_version,
        local.model_version,
    ) != ("quick-v3", "local-review-v5"):
        raise ValueError("This diagnostic requires paired v3 estimates and v5 reviews.")
    for key in TechnicalResponse.model_fields:
        if getattr(quick, key) != getattr(local, key):
            raise ValueError("Technical measurements differ between backends.")
    raw = {}
    for key in AestheticResponse.model_fields:
        points = 100 * (2 * getattr(local, key) - getattr(quick, key))
        # The model is required to return integer points. Reject a skipped
        # review, rounded attributes or an incompatible estimator.
        if (
            not isclose(points, round(points), abs_tol=1e-8)
            or not 0 <= round(points) <= 100
        ):
            raise ValueError(f"Could not recover the original {key} judgment.")
        raw[key] = round(points) / 100
    return local.model_copy(update=raw)


def run(root: Path, split: str, save: Path) -> dict:
    cache = Cache(root / "eval.db")
    reducer = ScoringReducer(get_default_config())
    rows = {}
    with TemporaryDirectory() as temp:
        for record in records(root, split, Path(temp)):
            image_id = record.image_id
            quick = cache.get_attributes(image_id, QuickClient.model_name, "quick-v3")
            local = cache.get_attributes(
                image_id, QwenLocalClient.model_name, "local-review-v5"
            )
            review = cache.get_inference(
                image_id, QwenLocalClient.model_name, "local-review-v5"
            )
            if not quick or not local or not review:
                raise ValueError("Run both backends on the same split first.")
            if "Local AI was skipped." in review.raw_response["critique"]:
                raise ValueError(f"No Qwen rating for {record.filename}.")
            result = reducer.compute_scores(
                image_id, record.filename, recover(quick, local)
            )
            rows[record.filename] = {key: rating(result, key) for key in CRITERIA}
    stats = summarize(rows, split, 20)
    write_scores(save, rows)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--split", choices=SPLITS, required=True)
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.data, args.split, args.save), indent=2))
