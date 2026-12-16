"""Compare the one Curator order to a fixed public reference, offline."""

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from photo_score.inference.local.curator import REVISION, Curator
from photo_score.storage.cache import Cache
from photo_score.triage.selection import curator_ratings

from .dataset import CONDITIONS, HERE, SPLITS, records, references, split_for, variant
from .metrics import compare


def generate(data: Path, folder: Path) -> None:
    model = Curator()
    cache = Cache(data / "eval.db")
    folder.mkdir(parents=True, exist_ok=True)
    for split in SPLITS:
        with TemporaryDirectory() as scratch:
            photos = records(data, split, Path(scratch))
            ratings, hits = curator_ratings(photos, cache, model.assess)
        if len(ratings) != len(photos):
            raise ValueError(f"{split} has missing predictions.")
        path = folder / f"{REVISION}-{split}.tsv"
        with path.open("x", encoding="utf-8", newline="") as output:
            writer = csv.writer(output, delimiter="\t", lineterminator="\n")
            writer.writerow(("file", "keepers"))
            writer.writerows((r.filename, ratings[r.image_id]) for r in photos)
        print(f"{split} · {len(photos)} photos · {hits} cache hits")


def compare_saved(folder: Path, split: str, criteria: str = "portfolio") -> dict:
    """Curator has a single score. A different criterion changes only the reference."""
    source = folder / f"{REVISION}-{split}.tsv"
    with source.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    ratings = {r["file"]: float(r["keepers"]) for r in rows}
    labels = references()
    names = sorted(n for n in labels if split_for(n) == split)
    extra = {variant(n) for n in names} if split == "stress" else set()
    if (
        len(rows) != len(ratings)
        or set(ratings) != set(names) | extra
        or any(not 0 <= v <= 100 for v in ratings.values())
    ):
        raise ValueError(f"Provide exactly one valid Curator score per {split} file.")
    order = sorted(names, key=ratings.get, reverse=True)
    result = compare(
        {name: float(labels[name][criteria]) for name in names},
        {name: ratings[name] for name in names},
        order,
    )
    if extra:
        result["original_wins"] = {
            condition: sum(
                ratings[n] > ratings[variant(n)]
                for n in names
                if variant(n).startswith(condition + "-")
            )
            for condition in CONDITIONS
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data", type=Path, help="Verified public images for a new run."
    )
    parser.add_argument("--results", type=Path, default=HERE / "results")
    args = parser.parse_args()
    if args.data:
        generate(args.data, args.results)
    for split in SPLITS:
        result = compare_saved(args.results, split)
        print(split, "Spearman", result["spearman"], "pairs", result["pairs_pct"])
        if split == "stress":
            print("Original wins", result["original_wins"])
