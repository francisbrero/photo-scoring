"""Run local photo triage or recompute a report from saved ratings, offline."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from photo_score.config import get_default_config
from photo_score.inference.factory import create_inference_client
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.storage.cache import Cache
from photo_score.triage.local import CRITERIA, photo_scores, rating, shortlist

from .dataset import SPLITS, records, references
from .metrics import read_scores, summarize, write_scores


def run(args: argparse.Namespace) -> dict:
    if args.report:
        return summarize(read_scores(args.report), args.split, args.top)
    if not args.data or not args.backend or not args.save:
        raise ValueError("Set --data, --backend and --save for a new run.")
    with TemporaryDirectory() as scratch:
        photos = records(args.data, args.split, Path(scratch))
        # Never pass labels to the scorer or mix the benchmark with the user's library.
        cache = Cache(args.data / "eval.db")
        with create_inference_client(backend=args.backend) as client:
            start = perf_counter()
            pipeline = ScoringPipeline(get_default_config(), cache, client)
            results = photo_scores(
                photos,
                pipeline,
                progress=lambda i, n: print(f"{i + 1}/{n}", flush=True),
            )
            elapsed = perf_counter() - start
    if len(results) != len(photos):
        raise ValueError("One or more reviews failed. No partial ranking was saved.")
    originals = references()
    natural = [r for r in results if r.image_path in originals]
    count = max(1, len(natural) * args.top // 100)
    picks = {
        key: [r.image_path for r in shortlist(natural, key, count)] for key in CRITERIA
    }
    data = {r.image_path: {key: rating(r, key) for key in CRITERIA} for r in results}
    summary = summarize(data, args.split, args.top, picks)
    write_scores(args.save, data)
    print(
        f"{pipeline.name} {pipeline.version}, {elapsed:.1f}s, {pipeline.hits} cache hits"
    )
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=SPLITS, required=True)
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--data", type=Path)
    parser.add_argument("--backend", choices=("quick", "local"))
    parser.add_argument("--save", type=Path)
    parser.add_argument("--report", type=Path)
    print(json.dumps(run(parser.parse_args()), indent=2))
