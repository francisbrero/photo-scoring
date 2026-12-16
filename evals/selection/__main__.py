"""Compare offline selections against independent owner ratings on REAL-CUR."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path
from statistics import correlation, mean

from evals.triage.metrics import ranks
from photo_score.config import get_default_config
from photo_score.inference.factory import create_inference_client
from photo_score.inference.local.curator import Curator
from photo_score.scoring.pipeline import ScoringPipeline
from photo_score.storage.cache import Cache
from photo_score.triage.keepers import evaluate_keepers
from photo_score.triage.local import CRITERIA, photo_scores, rating
from photo_score.triage.selection import curator_ratings, rank_photos

from .dataset import SPLITS, albums, records, references

Rankings = dict[str, list[str]]


def rank(
    root: Path, split: str, backend: str, criteria: str, *, group_similar: bool = False
) -> Rankings:
    """Rank each complete album independently and never pass ratings to a model."""
    if backend not in ("quick", "local", "curator"):
        raise ValueError("This benchmark runs offline.")
    if backend == "curator" and criteria != "keepers":
        raise ValueError("Curator ranks for keepers.")
    rankings = {}
    cache = Cache(root / "eval.db")
    curator = Curator() if backend == "curator" else None
    with (
        nullcontext() if curator else create_inference_client(backend=backend)
    ) as client:
        pipeline = ScoringPipeline(get_default_config(), cache, client)
        for album in albums(split):
            photos = records(root, album)
            if curator:
                ratings, _ = curator_ratings(photos, cache, curator.assess)
            else:
                scored = photo_scores(photos, pipeline)
                ratings = {r.image_id: rating(r, criteria) for r in scored}
            result = rank_photos(photos, ratings, cache, group_similar=group_similar)
            rankings[album] = [r.image_id for r in result.ordered]
    return rankings


def save_rankings(path: Path, rankings: Rankings) -> None:
    """Save a method's full ranking outside version control for offline replay."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        json.dump(rankings, file, indent=2, sort_keys=True)
        file.write("\n")


def report(root: Path, split: str, rankings: Rankings) -> str:
    """Count all 5/5 photos, with a strict per-owner 30% budget and no tie cuts."""
    if not isinstance(rankings, dict) or set(rankings) != set(albums(split)):
        raise ValueError(f"Provide exactly the {split} albums.")
    lines = [
        "| Album | Reviewed | 5/5 hits | Misses | Recall | Precision | To 90% | Unscored | ρ |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    rows = []
    for album in albums(split):
        labels = references(root, album)
        keepers = [image_id for image_id, value in labels.items() if value == 5]
        order = rankings[album]
        r = evaluate_keepers(list(labels), keepers, order)
        if r.recall is None:
            raise ValueError(f"{album} has no 5/5 owner ratings.")
        rows.append(r)

        # Secondary diagnostic uses all five ordinal levels, including ties.
        rho = "—"
        if not r.unscored:
            ordinal = ranks([labels[i] for i in order])
            rho = f"{correlation(ordinal, range(len(order), 0, -1)):.3f}"
        precision = "—" if r.precision is None else f"{r.precision:.1%}"
        lines.append(
            f"| {album} | {r.reviewed}/{r.total_input} | {r.hits}/{r.keeper_count} |"
            f" {r.misses} | {r.recall:.1%} | {precision} | {r.min_review_for_90 or '—'} |"
            f" {r.unscored} | {rho} |"
        )

    hits = sum(r.hits for r in rows)
    keepers_total = sum(r.keeper_count for r in rows)
    reviewed = sum(r.reviewed for r in rows)
    total = sum(r.total_input for r in rows)
    random_hits = sum(r.keeper_count * r.review_fraction for r in rows)
    lines.extend(
        [
            "",
            (
                f"Reviewed {reviewed}/{total} ({reviewed / total:.1%}). "
                f"Recovered {hits}/{keepers_total} five-star photos ({hits / keepers_total:.1%})."
            ),
            f"Uniform random review would recover {random_hits:.1f} on average.",
            (
                f"Mean owner recall {mean(r.recall for r in rows):.1%}. "
                f"{sum(bool(r.passed) for r in rows)}/{len(rows)} albums met the target."
            ),
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--split", choices=SPLITS, default="dev")
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--backend", choices=("quick", "local", "curator"), default="quick"
    )
    parser.add_argument("--group-similar", action="store_true")
    source.add_argument("--rankings", type=Path, nargs="+", help="Replay ranked JSON.")
    parser.add_argument("--criteria", choices=CRITERIA)
    parser.add_argument("--save", type=Path, help="New file for the full rankings.")
    args = parser.parse_args()
    if args.rankings:
        if args.save or args.criteria or args.group_similar:
            parser.error(
                "Use --save, --criteria and --group-similar only for new rankings."
            )
        for path in args.rankings:
            saved = json.loads(path.read_text(encoding="utf-8"))
            print(path.name)
            print(report(args.data, args.split, saved))
        return
    if args.backend == "curator" and args.criteria:
        parser.error("Curator ranks for keepers. Omit --criteria.")
    criterion = args.criteria or (
        "keepers" if args.backend == "curator" else "portfolio"
    )
    result = rank(
        args.data, args.split, args.backend, criterion, group_similar=args.group_similar
    )
    if args.save:
        save_rankings(args.save, result)
    grouping = " · grouped" if args.group_similar else ""
    print(f"{args.backend} · {criterion} · {args.split}{grouping}")
    print(report(args.data, args.split, result))


if __name__ == "__main__":
    main()
