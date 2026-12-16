"""Explore preference learning on REAL-CUR development albums, offline."""

from __future__ import annotations

import argparse
import base64
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from photo_score.inference.local import apple, curator
from photo_score.storage.cache import Cache
from photo_score.triage.groups import group_photos
from photo_score.triage.selection import blend

from ..triage.metrics import ranks
from .dataset import albums, records, references

if TYPE_CHECKING:
    from numpy import ndarray

REPEATS = 40
WEIGHT = 0.6
BASES = ("curator", "apple", "apple-ranked", "apple-curator")
Counts = tuple[int, int, int, int]  # hits, keepers, reviewed, total


def load_dev(
    root: Path, cache: Cache, album: str, base: str
) -> tuple[ndarray, list[list[int]], ndarray, ndarray]:
    """Only use complete production predictions for the requested dev owner."""
    if album not in albums("dev") or base not in BASES:
        raise ValueError("Choose a development album and a cached base model.")
    import numpy as np

    photos = records(root, album)
    positions = {p.image_id: i for i, p in enumerate(photos)}
    vectors, scores = [], []
    for image_id in positions:
        row = cache.get_inference(image_id, curator.MODEL, curator.REVISION)
        if row is None:
            raise ValueError("Run the Curator development benchmark first.")
        data = curator.Assessment.model_validate(row.raw_response)
        raw = base64.b64decode(data.embedding, validate=True)
        vectors.append(np.frombuffer(raw, dtype="<f4"))
        scores.append([data.score])
        if base != "curator":
            native = cache.get_inference(image_id, apple.MODEL, apple.revision())
            if native is None:
                raise ValueError("Run the Apple Vision development benchmark first.")
            scores[-1].append(
                apple.VisionRating.model_validate(native.raw_response).score
            )

    x = np.asarray(vectors, dtype=float)
    norm = np.linalg.norm(x, axis=1, keepdims=True)
    if x.shape[1] != 768 or not np.allclose(norm, 1):
        raise ValueError("Expected normalized Curator embeddings.")
    x /= norm
    visual = [[positions[i] for i in group] for group in group_photos(photos)]
    labels = references(root, album)
    return x @ x.T, visual, np.array(scores), np.array([labels[i] for i in positions])


def baseline(scores: ndarray, base: str) -> ndarray:
    """Recompute relative ranks using the query collection alone."""
    import numpy as np

    if base == "apple-curator":
        aesthetic, vision = [
            {str(i): float(s) for i, s in enumerate(column)} for column in scores.T
        ]
        return np.array(list(blend(vision, aesthetic).values()))
    if base == "apple-ranked":
        return np.array(ranks(scores[:, 1].tolist()))
    return scores[:, 0 if base == "curator" else 1]


def clusters(
    sim: ndarray, visual: list[list[int]], threshold: float
) -> list[list[int]]:
    """Join all transitively connected CLIP neighbors and app burst groups."""
    import numpy as np

    edges = sim >= threshold
    for group in visual:
        edges[np.ix_(group, group)] = True
    unseen = set(range(len(sim)))
    groups = []
    while unseen:
        stack = [min(unseen)]
        group = []
        while stack:
            i = stack.pop()
            if i in unseen:
                unseen.remove(i)
                group.append(i)
                stack.extend(np.flatnonzero(edges[i]))
        groups.append(group)
    return groups


def partition(
    groups: list[list[int]], fraction: float, seed: int
) -> tuple[ndarray, ndarray]:
    """Sample whole clusters without consulting any ratings."""
    import numpy as np

    n = sum(map(len, groups))
    remaining = round(n * fraction)
    history = np.zeros(n, dtype=bool)
    for index in np.random.default_rng(seed).permutation(len(groups)):
        group = groups[index]
        if len(group) <= remaining:
            history[group] = True
            remaining -= len(group)
    if remaining:
        raise ValueError("Cannot fill the history quota without splitting a group.")
    return np.flatnonzero(history), np.flatnonzero(~history)


def _z(values: ndarray) -> ndarray:
    import numpy as np

    centered = values - values.mean(axis=0)
    sd = centered.std(axis=0)
    return np.divide(centered, sd, out=np.zeros_like(centered), where=sd > 1e-8)


def ridge(train: ndarray, cross: ndarray, decisions: ndarray) -> ndarray:
    """Centered linear kernel ridge, unit penalty, independent output columns."""
    import numpy as np

    offset = train.mean(axis=0) - train.mean()
    kernel = train - train.mean(axis=1, keepdims=True) - offset
    query = cross - cross.mean(axis=1, keepdims=True) - offset
    weights = np.linalg.solve(kernel + np.eye(len(train)), _z(decisions))
    return _z(query @ weights)


def history_scores(
    train: ndarray, cross: ndarray, scores: ndarray, stars: ndarray, seed: int
) -> dict[str, ndarray]:
    """Fit on history alone. Query ratings are unavailable to every method."""
    import numpy as np

    targets = np.column_stack((stars == 5, stars))
    shuffled = np.random.default_rng([seed, 1]).permutation(targets)
    binary, ordinal, fake_binary, fake_stars = ridge(
        train, cross, np.column_stack((targets, shuffled))
    ).T
    base = _z(scores)
    return {
        "base": base,
        "binary": base + WEIGHT * binary,
        "stars": base + WEIGHT * ordinal,
        "shuffled binary": base + WEIGHT * fake_binary,
        "shuffled stars": base + WEIGHT * fake_stars,
        "binary alone": binary,
        "stars alone": ordinal,
    }


def interactive(
    sim: ndarray, scores: ndarray, decide: Callable[[int], int], *, binary: bool
) -> list[int]:
    """Reveal a label only after spending a review slot on that photo."""
    import numpy as np

    seen, decisions = [], []
    pool = np.arange(len(scores))
    for _ in range(len(scores) * 3 // 10):
        values = _z(scores[pool])
        ready = (
            min(decisions.count(0), decisions.count(1)) >= 2
            if binary
            else len(decisions) >= 4
        )
        if ready:
            values += WEIGHT * ridge(
                sim[np.ix_(seen, seen)], sim[np.ix_(pool, seen)], np.array(decisions)
            )
        best = int(values.argmax())
        seen.append(int(pool[best]))
        decisions.append(decide(seen[-1]))
        pool = np.delete(pool, best)
    return seen


def _counts(stars: ndarray, order: list[int] | ndarray) -> Counts:
    budget = len(stars) * 3 // 10
    picks = order[:budget]
    keepers = stars == 5
    if not keepers.any() or len(set(picks)) != budget:
        raise ValueError("Expected five-star photos and a full distinct shortlist.")
    return int(keepers[picks].sum()), int(keepers.sum()), budget, len(stars)


def summarize(rows: list[dict[str, Counts]], repeats: int) -> str:
    """Pair every condition by owner, averaging repetitions within owner first."""
    import numpy as np

    counts = {
        method: np.array([row[method] for row in rows]).reshape(-1, repeats, 4)
        for method in rows[0]
    }
    n = len(counts["base"])
    draws = np.random.default_rng(42).integers(n, size=(20_000, n))
    _, _, reviewed, total = counts["base"].sum(axis=(0, 1))
    lines = [
        f"Reviewed {reviewed}/{total} ({reviewed / total:.2%})",
        "Method          Hits/keepers   Pooled   Mean   Change [owner resampling]   Wins",
    ]
    owners = {
        method: (100 * v[:, :, 0] / v[:, :, 1]).mean(axis=1)
        for method, v in counts.items()
    }
    for method, values in counts.items():
        hits, keepers, _, _ = values.sum(axis=(0, 1))
        recall = owners[method]
        delta = recall - owners["base"]
        low, high = np.quantile(delta[draws].mean(axis=1), [0.025, 0.975])
        lines.append(
            f"{method:16}{hits:5}/{keepers:<8}{hits / keepers:6.1%}  {recall.mean():5.1f}%"
            f"  {delta.mean():+5.1f} [{low:+5.1f}, {high:+5.1f}]           {(delta > 0).sum()}/{n}"
        )
        if repeats == 1:
            per_owner = "  ".join(f"{h}/{k}" for h, k, _, _ in values[:, 0])
            lines.append(
                f"  By owner  {per_owner}  ·  {(recall >= 90).sum()}/{n} met 90%"
            )
    return "\n".join(lines)


def study(root: Path, base: str = "curator") -> str:
    if not (root / "eval.db").is_file():
        raise ValueError("Prepare development scores in eval.db first.")
    import numpy as np

    cache = Cache(root / "eval.db")
    live = []
    history = defaultdict(list)
    for album in albums("dev"):
        sim, visual, raw, labels = load_dev(root, cache, album, base)
        scores = baseline(raw, base)
        orders = {
            "base": np.argsort(-scores, kind="stable"),
            "binary": interactive(
                sim, scores, lambda i, y=labels: int(y[i] == 5), binary=True
            ),
            "stars": interactive(
                sim, scores, lambda i, y=labels: int(y[i]), binary=False
            ),
        }
        live.append(
            {method: _counts(labels, order) for method, order in orders.items()}
        )
        for threshold in (0.93, 0.90):
            groups = clusters(sim, visual, threshold)
            for fraction in (0.20, 0.35, 0.50):
                for repeat in range(REPEATS):
                    seed = 100 * int(album[-2:]) + repeat
                    past, query = partition(groups, fraction, seed)
                    predictions = history_scores(
                        sim[np.ix_(past, past)],
                        sim[np.ix_(query, past)],
                        baseline(raw[query], base),
                        labels[past],
                        seed,
                    )
                    history[threshold, fraction].append(
                        {
                            method: _counts(
                                labels[query], np.argsort(-values, kind="stable")
                            )
                            for method, values in predictions.items()
                        }
                    )
    lines = [
        f"Development · {base} · charged interactive review",
        "Owners  " + "  ".join(albums("dev")),
        summarize(live, 1),
    ]
    for (threshold, fraction), rows in history.items():
        lines.append(
            f"\nCosine ≥ {threshold} · simulated history {fraction:.0%} · {REPEATS} repeats"
        )
        lines.append(summarize(rows, REPEATS))
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--base", choices=BASES, default="curator")
    args = parser.parse_args()
    try:
        print(study(args.data, args.base))
    except ModuleNotFoundError as exc:
        parser.error(f"{exc}. Run with --extra curator.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
