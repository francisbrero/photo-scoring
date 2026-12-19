"""Replay a photographer's brief against mismatched briefs using local features."""

import argparse
import base64
import itertools
import json
from pathlib import Path
from statistics import mean

import httpx

from evals.triage.metrics import ranks
from photo_score.inference.local import apple, artifacts, curator
from photo_score.storage.cache import Cache
from photo_score.storage.models import ImageRecord
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.selection import blend, saved_rating

BRIEFS = {
    "bicycles": "the mechanical detail of bicycle drivetrains",
    "pavement": "reflections of lights in wet pavement at night",
    "lully": "the vineyards, flowers and farmhouses of a Swiss village",
    "gallery": "the work behind an art gallery and its opening ceremony",
    "night": "black and white landscapes at night in northern Spain",
    "walks": "a familiar landscape with an eerie, otherworldly atmosphere",
}
BASE = curator.VISION.url.partition("onnx/")[0]
TOKENIZER = curator.Artifact(
    "tokenizer.json",
    BASE + "tokenizer.json",
    2_224_081,
    "72ed5c96db5729294468543e4bc75fce14ca63f58e37300290189ba1c1e52b85",
)
TEXT = curator.Artifact(
    "text_model_int8.onnx",
    BASE + "onnx/text_model_int8.onnx",
    124_414_449,
    "10b25d20d2649b01f9cf244c741849c7d72fb15b9fe1ff594c11bbb78b1e18dc",
)


def text_encoder(path: Path):
    """Load the pinned CPU encoder used by the local text comparisons."""
    import numpy as np
    import onnxruntime as rt
    from tokenizers import Tokenizer

    if not all(item.valid(path / item.filename) for item in (TOKENIZER, TEXT)):
        raise ValueError("Install the study's text encoder with --download first.")
    tokenizer = Tokenizer.from_file(str(path / TOKENIZER.filename))
    settings = rt.SessionOptions()
    settings.intra_op_num_threads = 2
    session = rt.InferenceSession(
        str(path / TEXT.filename), settings, providers=["CPUExecutionProvider"]
    )

    def encode(text: str):
        ids = tokenizer.encode(text).ids
        if len(ids) > 77:
            raise ValueError("Use a short description.")
        result = session.run(None, {"input_ids": np.array([ids], dtype=np.int64)})
        return result[0][0]

    return encode


def directions(path: Path, prompts: dict[str, str]) -> dict:
    """The text encoder sees neither photos nor any information about a ranking."""
    import numpy as np

    raw = text_encoder(path)

    def encode(text: str):
        vector = raw(text)
        return (vector / np.linalg.norm(vector)).astype(float)

    neutral = encode("a photo")
    result = {}
    for key, phrase in prompts.items():
        delta = encode("a photo of " + phrase) - neutral
        length = np.linalg.norm(delta)
        if not phrase.strip() or not np.isfinite(length) or length <= 0:
            raise ValueError("Provide a distinct subject.")
        result[key] = delta / length
    return result


def order(initial: dict[str, float], similarity: dict[str, float]) -> list[str]:
    """60% initial rank plus 40% relevance. Preserve exact ties."""
    if not initial or initial.keys() != similarity.keys():
        raise ValueError("Both rankings must cover the whole collection.")
    ids = sorted(initial)
    base = ranks([initial[i] for i in ids])
    topic = ranks([similarity[i] for i in ids])
    scores = {key: 3 * a + 2 * b for key, a, b in zip(ids, base, topic, strict=True)}
    return sorted(ids, key=scores.get, reverse=True)


def rank(
    cache: Cache,
    photos: list[ImageRecord],
    prompts: dict,
    *,
    with_vision: bool = False,
) -> dict[str, list[str]]:
    """Construct all orders before opening any answer key."""
    import numpy as np

    vectors = []
    baseline = {}
    native = {}
    for photo in photos:
        key = photo.image_id
        row = cache.get_inference(key, curator.MODEL, curator.REVISION)
        if not row:
            raise ValueError("Run Curator on this collection first.")
        assessment = curator.Assessment.model_validate(row.raw_response)
        baseline[key] = assessment.score * 100
        data = base64.b64decode(assessment.embedding, validate=True)
        vectors.append(np.frombuffer(data, dtype="<f4"))
        if with_vision:
            value = saved_rating(key, cache, (apple.MODEL, apple.revision()))
            if value is None:
                raise ValueError("Run Apple Vision on this collection first.")
            native[key] = value
    if with_vision:
        baseline = blend(native, baseline)
    features = np.stack(vectors)
    if not np.allclose(np.linalg.norm(features, axis=1), 1):
        raise ValueError("Expected complete normalized image features.")
    orders = {"unguided": sorted(sorted(baseline), key=baseline.get, reverse=True)}
    for name, vector in prompts.items():
        similarity = dict(zip(baseline, (features @ vector).tolist(), strict=True))
        orders[name] = order(baseline, similarity)
    return orders


def measure(orders: dict, labels: dict) -> dict:
    """Compare the original pairing with all 720 assignments of briefs."""
    hits = {}
    reports = {}
    for name in BRIEFS:
        group = orders[name]
        stats = {
            k: evaluate_keepers(group["unguided"], labels[name], v)
            for k, v in group.items()
        }
        if any(s.unscored for s in stats.values()):
            raise ValueError("The study requires complete cached predictions.")
        hits[name] = {k: v.hits for k, v in stats.items()}
        reports[name] = {
            k: stats[k].model_dump(
                include={"hits", "min_review_for_90", "keeper_count"}
            )
            for k in ("unguided", name)
        }
    controls = [
        sum(hits[name][other] for name, other in zip(BRIEFS, perm, strict=True))
        for perm in itertools.permutations(BRIEFS)
    ]
    return {
        "projects": reports,
        "unguided": sum(row["unguided"] for row in hits.values()),
        "matched": controls[0],
        "permutations": len(controls),
        "mean": mean(controls),
        "at_least_as_good": sum(n >= controls[0] for n in controls),
    }


if __name__ == "__main__":
    from evals.selection.public import answers, inputs

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--shoots", type=Path)
    parser.add_argument("--landscapes", type=Path)
    parser.add_argument("--with-vision", action="store_true")
    args = parser.parse_args()
    if args.download:
        args.weights.mkdir(parents=True, mode=0o700, exist_ok=True)
        with httpx.Client(
            follow_redirects=True, trust_env=False, timeout=180
        ) as client:
            for item in (TOKENIZER, TEXT):
                artifacts._download(client, item, args.weights)
    else:
        if not args.shoots or not args.landscapes:
            parser.error("Provide the prepared --shoots and --landscapes directories.")
        prompts = directions(args.weights, BRIEFS)
        orders = {}
        roots = {"shoots": args.shoots, "landscapes": args.landscapes}
        for study, root in roots.items():
            cache = Cache(root / "eval.db")
            for name, photos in inputs(root, study).items():
                orders[name] = rank(
                    cache, photos, prompts, with_vision=args.with_vision
                )
        labels = {k: v for s, r in roots.items() for k, v in answers(r, s).items()}
        print(json.dumps(measure(orders, labels), indent=2))
