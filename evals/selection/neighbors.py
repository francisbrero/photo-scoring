"""Compare each frame against its closest relative in pinned public inputs."""

import argparse
import base64
import json
from pathlib import Path

from evals.shoots.projects import SHEET_STUDIES, commitment
from evals.triage.metrics import ranks
from photo_score.inference.local import apple, curator
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.comparison import saved_scores
from photo_score.triage.keepers import evaluate_keepers

from .public import BURST_STUDIES, answers, inputs
from .ranking import rank_collections

FEATURES = "eval/apple-feature-print-v2"
REFERENCE = "Apple Vision + Curator"
CANDIDATE = "Neighbor comparison"


def feature_print(cache: Cache, record: ImageRecord) -> bytes:
    """Get a Vision feature print on upright public crops, with no EXIF rotation."""
    record.require_current()
    key = record.image_id, FEATURES, apple.revision()
    stored = cache.get_inference(*key)
    if stored:
        return base64.b64decode(stored.raw_response["embedding"], validate=True)
    if not apple.available():
        raise ValueError("This benchmark requires Apple Vision on macOS 15+.")

    import objc
    import Vision
    from Foundation import NSURL

    with objc.autorelease_pool():
        request = Vision.VNGenerateImageFeaturePrintRequest.alloc().init()
        request.setRevision_(2)
        request.setImageCropAndScaleOption_(Vision.VNImageCropAndScaleOptionScaleFill)
        url = NSURL.fileURLWithPath_(str(record.file_path))
        handler = Vision.VNImageRequestHandler.alloc().initWithURL_orientation_options_(
            url, 1, {}
        )
        ok, _ = handler.performRequests_error_([request], None)
        if not ok or not request.results():
            raise ValueError("Incomplete feature print.")
        result = request.results()[0]
        vector = bytes(result.data())
        if len(vector) != 4 * result.elementCount():
            raise ValueError("Unexpected feature print type.")
    record.require_current()
    cache.store_inference(*key, {"embedding": base64.b64encode(vector).decode()})
    return vector


def similarity(vectors: list[bytes]):
    """Cosines in the model's original float32 precision."""
    import numpy as np

    matrix = np.stack([np.frombuffer(row, dtype="<f4") for row in vectors])
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    if not np.all(np.isfinite(norms)) or np.any(norms == 0):
        raise ValueError("Each photo requires a valid feature vector.")
    unit = matrix / norms
    return unit @ unit.T


def adjust(scores: list[float], appeal: list[float], technical: list[float], pairs):
    """Reward a relative win only in collections with frequent retakes."""
    import numpy as np

    n = len(scores)
    if (
        n < 2
        or len(appeal) != n
        or len(technical) != n
        or pairs.shape != (n, n)
        or not np.isfinite(pairs).all()
    ):
        raise ValueError("Need a complete comparison of at least two photographs.")
    pairs = pairs.copy()
    np.fill_diagonal(pairs, -np.inf)
    nearest = np.argmax(pairs, axis=1)
    proximity = pairs.max(axis=1)
    strength = np.clip((proximity - 0.80) / 0.04, 0, 1)
    prevalence = np.clip((np.median(proximity) - 0.91) / 0.05, 0, 1)

    def preference(values):
        array = np.asarray(values)
        return np.sign(array - array[nearest])

    vote = (2 * preference(appeal) + preference(technical)) / 3
    return (np.asarray(ranks(scores)) - 0.5) / n + 0.4 * strength * prevalence * vote


def visual_similarity(photos: list[ImageRecord], cache: Cache):
    """Return one pairwise similarity matrix in the supplied photo order."""
    vectors = []
    for photo in photos:
        result = cache.get_inference(photo.image_id, curator.MODEL, curator.REVISION)
        if result is None:
            raise ValueError("Cache the Curator ratings first.")
        vectors.append(
            base64.b64decode(result.raw_response["embedding"], validate=True)
        )
    return (
        similarity(vectors) + similarity([feature_print(cache, p) for p in photos])
    ) / 2


def orders(records: list[ImageRecord], cache: Cache) -> dict[str, list[str]]:
    """Construct all orders without reading labels. Break ties in content order."""
    photos = sorted(records, key=lambda p: p.image_id)
    scores = dict(saved_scores(photos, cache))
    required = (
        REFERENCE,
        "Curator",
        "Technical quality",
        "Apple Vision",
        "Quick · Portfolio",
    )
    if set(required).difference(scores):
        raise ValueError("Run Quick and Apple Vision + Curator on the full set first.")
    pairs = visual_similarity(photos, cache)
    ids = [r.image_id for r in photos]
    columns = [[scores[m][key] for key in ids] for m in required[:3]]
    scores[CANDIDATE] = dict(zip(ids, adjust(*columns, pairs), strict=True))
    return {
        method: sorted(ids, key=scores[method].get, reverse=True)
        for method in (*required, CANDIDATE)
    }


def run(root: Path, study: str, *, freeze: bool = False, score: bool = False) -> dict:
    images = inputs(root, study)
    if score:
        rank_collections(root, images.items(), "quick", "portfolio")
        rank_collections(root, images.items(), "apple-curator", "keepers")
    if not (root / "eval.db").is_file():
        raise ValueError("Cache the predictions before testing.")
    cache = Cache(root / "eval.db")
    ranked = {name: orders(photos, cache) for name, photos in images.items()}
    if freeze:
        return {name: commitment(methods) for name, methods in ranked.items()}

    references = answers(root, study)
    report = {}
    for name, methods in ranked.items():
        ids = [r.image_id for r in images[name]]
        report[name] = {
            label: evaluate_keepers(ids, references[name], order).model_dump(
                include={
                    "budget",
                    "keeper_count",
                    "hits",
                    "min_review_for_90",
                    "unscored",
                }
            )
            for label, order in methods.items()
        }
    return report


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
            "frames",
            *BURST_STUDIES,
            *SHEET_STUDIES,
        ),
        required=True,
    )
    parser.add_argument(
        "--score", action="store_true", help="Run missing offline predictions first."
    )
    parser.add_argument(
        "--freeze",
        action="store_true",
        help="Commit the orders without reading labels.",
    )
    args = parser.parse_args()
    result = run(args.data, args.study, freeze=args.freeze, score=args.score)
    print(json.dumps(result, indent=2))
